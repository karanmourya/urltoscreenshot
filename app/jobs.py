"""Async job store + webhook dispatch.

Jobs live in memory by default. Set PIXFORGE_REDIS_URL to keep them in Redis
instead, so they survive restarts and can be polled from any instance behind
a load balancer. Redis expires keys on its own (same TTL), so no sweep needed.
"""
import hashlib
import hmac
import json
import logging
import secrets
import time
from dataclasses import asdict, dataclass, field

import httpx

from app import config

logger = logging.getLogger("pixforge.jobs")

JOB_TTL = config.JOB_TTL_SECONDS  # seconds


@dataclass
class Job:
    job_id: str
    access_token: str
    url: str
    status: str = "pending"  # pending -> processing -> completed | failed
    created_at: float = field(default_factory=time.time)
    finished_at: float | None = None
    result: dict | None = None   # on success
    error: str | None = None     # on failure
    webhook_url: str | None = None
    webhook_secret: str | None = None


def _now() -> float:
    return time.time()


def _expired(job: Job) -> bool:
    return _now() - job.created_at > JOB_TTL


class MemoryStore:
    name = "memory"

    def __init__(self) -> None:
        self._jobs: dict[str, Job] = {}
        self._by_token: dict[str, str] = {}

    async def save(self, job: Job) -> None:
        self._jobs[job.job_id] = job
        self._by_token[job.access_token] = job.job_id

    async def get(self, job_id: str) -> Job | None:
        job = self._jobs.get(job_id)
        if job is not None and _expired(job):
            self._drop(job)
            return None
        return job

    async def get_by_token(self, access_token: str) -> Job | None:
        job_id = self._by_token.get(access_token)
        return await self.get(job_id) if job_id else None

    async def sweep(self) -> None:
        for job in [j for j in self._jobs.values() if _expired(j)]:
            self._drop(job)

    async def close(self) -> None:
        pass

    def _drop(self, job: Job) -> None:
        self._jobs.pop(job.job_id, None)
        self._by_token.pop(job.access_token, None)


class RedisStore:
    name = "redis"

    def __init__(self, url: str) -> None:
        import redis.asyncio as redis  # optional dependency path

        self._r = redis.from_url(url, decode_responses=True)
        self._prefix = f"{config.PRODUCT_NAME.lower()}:"

    async def ping(self) -> None:
        await self._r.ping()

    def _job_key(self, job_id: str) -> str:
        return f"{self._prefix}job:{job_id}"

    def _token_key(self, token: str) -> str:
        return f"{self._prefix}token:{token}"

    async def save(self, job: Job) -> None:
        # Keep the original deadline: every save re-applies what's left of it.
        ttl = max(1, int(JOB_TTL - (_now() - job.created_at)))
        async with self._r.pipeline(transaction=True) as pipe:
            pipe.set(self._job_key(job.job_id), json.dumps(asdict(job)), ex=ttl)
            pipe.set(self._token_key(job.access_token), job.job_id, ex=ttl)
            await pipe.execute()

    async def get(self, job_id: str) -> Job | None:
        raw = await self._r.get(self._job_key(job_id))
        return Job(**json.loads(raw)) if raw else None

    async def get_by_token(self, access_token: str) -> Job | None:
        job_id = await self._r.get(self._token_key(access_token))
        return await self.get(job_id) if job_id else None

    async def sweep(self) -> None:
        pass  # Redis expires keys itself.

    async def close(self) -> None:
        await self._r.aclose()


_store: MemoryStore | RedisStore = MemoryStore()


async def init_store() -> None:
    """Pick the job store at startup. Falls back to memory if Redis is down."""
    global _store
    if not config.REDIS_URL:
        logger.info("Job store: memory (set PIXFORGE_REDIS_URL to persist jobs).")
        return
    try:
        store = RedisStore(config.REDIS_URL)
        await store.ping()
    except Exception as exc:
        logger.error("Job store: Redis unreachable (%s); falling back to memory. "
                     "Jobs will not survive a restart.", exc)
        return
    _store = store
    logger.info("Job store: redis.")


async def close_store() -> None:
    await _store.close()


def store_name() -> str:
    return _store.name


async def create_job(url: str, webhook_url: str | None = None,
                     webhook_secret: str | None = None) -> Job:
    job = Job(
        job_id=secrets.token_hex(8),
        access_token=secrets.token_hex(16),
        url=url,
        webhook_url=webhook_url,
        webhook_secret=webhook_secret,
    )
    await _store.save(job)
    return job


async def save_job(job: Job) -> None:
    await _store.save(job)


async def get_job(job_id: str) -> Job | None:
    return await _store.get(job_id)


async def get_job_by_token(access_token: str) -> Job | None:
    """Find a live job by its access_token.

    Used by require_auth to validate anonymous Bearer job tokens, so that
    only tokens the service actually issued are accepted.
    """
    return await _store.get_by_token(access_token)


def public_view(job: Job) -> dict:
    return {
        "job_id": job.job_id,
        "status": job.status,
        "url": job.url,
        "created_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(job.created_at)),
        "finished_at": (time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(job.finished_at))
                        if job.finished_at else None),
        "result": job.result,
        "error": job.error,
    }


def _sign(secret: str, body: bytes) -> str:
    return hmac.new(secret.encode(), body, hashlib.sha256).hexdigest()


async def fire_webhook(job: Job) -> None:
    if not job.webhook_url:
        return
    payload = public_view(job)
    body = json.dumps(payload).encode()
    headers = {"Content-Type": "application/json"}
    if job.webhook_secret:
        headers[config.WEBHOOK_HEADER] = _sign(job.webhook_secret, body)
    try:
        async with httpx.AsyncClient(timeout=10) as client:
            await client.post(job.webhook_url, content=body, headers=headers)
    except Exception as exc:  # webhook failures must not crash the job flow
        logger.warning("Webhook delivery failed for %s: %s", job.job_id, exc)


async def sweep_expired() -> None:
    """Drop TTL-expired jobs. Call periodically from a background task."""
    await _store.sweep()

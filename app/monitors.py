"""Page monitoring: screenshot a page on a schedule, diff it against the last
capture, and call a webhook when it changes.

A monitor keeps its baseline image itself (share links expire, monitors
don't). Monitors live in Redis when REDIS_URL is set, so they survive
restarts; otherwise in memory and lost on restart.

The scheduler is a loop inside the app. If the process sleeps (Render's free
plan after ~15 idle minutes) no checks run until it wakes; due checks then run
straight away. Keep it awake by pinging /healthz, or use a paid plan.
"""
import asyncio
import json
import logging
import secrets
import time
from dataclasses import asdict, dataclass, field

import httpx

from app import browser as browser_mod, captures, config, diff, jobs, screenshot

logger = logging.getLogger("urltoscreenshot.monitors")

# A monitor emails nobody: after this many failed checks in a row it sends
# one monitor.failing webhook, then stays quiet until a check succeeds.
FAILING_AFTER = 3


@dataclass
class Monitor:
    monitor_id: str
    owner: str
    url: str
    interval_seconds: int
    threshold_percent: float
    options: dict = field(default_factory=dict)
    webhook_url: str | None = None
    webhook_secret: str | None = None
    base_url: str = ""          # host for share links (no request in the scheduler)
    created_at: float = field(default_factory=time.time)
    next_run_at: float = 0.0
    last_checked_at: float | None = None
    last_change_at: float | None = None
    checks: int = 0
    changes: int = 0
    consecutive_failures: int = 0
    last_error: str | None = None
    last_result: dict | None = None


def _iso(ts: float | None) -> str | None:
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(ts)) if ts else None


def public_view(m: Monitor) -> dict:
    return {
        "monitor_id": m.monitor_id,
        "url": m.url,
        "interval_minutes": round(m.interval_seconds / 60, 2),
        "threshold_percent": m.threshold_percent,
        "options": m.options,
        "webhook_url": m.webhook_url,
        "created_at": _iso(m.created_at),
        "next_check_at": _iso(m.next_run_at),
        "last_checked_at": _iso(m.last_checked_at),
        "last_change_at": _iso(m.last_change_at),
        "checks": m.checks,
        "changes": m.changes,
        "status": ("failing" if m.consecutive_failures >= FAILING_AFTER
                   else "waiting for first check" if m.checks == 0 else "ok"),
        "last_error": m.last_error,
        "last_result": m.last_result,
    }


# --- Stores -------------------------------------------------------------------

class MemoryStore:
    name = "memory"

    def __init__(self) -> None:
        self._monitors: dict[str, Monitor] = {}
        self._baselines: dict[str, bytes] = {}

    async def save(self, m: Monitor) -> None:
        self._monitors[m.monitor_id] = m

    async def get(self, monitor_id: str) -> Monitor | None:
        return self._monitors.get(monitor_id)

    async def all(self) -> list[Monitor]:
        return list(self._monitors.values())

    async def delete(self, monitor_id: str) -> None:
        self._monitors.pop(monitor_id, None)
        self._baselines.pop(monitor_id, None)

    async def get_baseline(self, monitor_id: str) -> bytes | None:
        return self._baselines.get(monitor_id)

    async def set_baseline(self, monitor_id: str, data: bytes) -> None:
        self._baselines[monitor_id] = data

    async def claim(self, monitor_id: str, seconds: int) -> bool:
        return True  # one process, one scheduler

    async def close(self) -> None:
        pass


class RedisStore:
    name = "redis"

    def __init__(self, url: str) -> None:
        import redis.asyncio as redis

        self._r = redis.from_url(url, decode_responses=False)
        self._p = f"{config.REDIS_PREFIX}monitor:"

    async def ping(self) -> None:
        await self._r.ping()

    async def save(self, m: Monitor) -> None:
        async with self._r.pipeline(transaction=True) as pipe:
            pipe.set(self._p + m.monitor_id, json.dumps(asdict(m)))
            pipe.sadd(self._p + "all", m.monitor_id)
            await pipe.execute()

    async def get(self, monitor_id: str) -> Monitor | None:
        raw = await self._r.get(self._p + monitor_id)
        return Monitor(**json.loads(raw)) if raw else None

    async def all(self) -> list[Monitor]:
        ids = [i.decode() for i in await self._r.smembers(self._p + "all")]
        out = []
        for monitor_id in ids:
            m = await self.get(monitor_id)
            if m:
                out.append(m)
        return out

    async def delete(self, monitor_id: str) -> None:
        await self._r.delete(self._p + monitor_id, self._p + monitor_id + ":baseline")
        await self._r.srem(self._p + "all", monitor_id)

    async def get_baseline(self, monitor_id: str) -> bytes | None:
        return await self._r.get(self._p + monitor_id + ":baseline")

    async def set_baseline(self, monitor_id: str, data: bytes) -> None:
        await self._r.set(self._p + monitor_id + ":baseline", data)

    async def claim(self, monitor_id: str, seconds: int) -> bool:
        """With several instances on one Redis, only one runs each check."""
        return bool(await self._r.set(self._p + monitor_id + ":lock", b"1",
                                      nx=True, ex=max(10, seconds - 5)))

    async def close(self) -> None:
        await self._r.aclose()


_store: MemoryStore | RedisStore = MemoryStore()
_scheduler: asyncio.Task | None = None


async def init_store() -> None:
    global _store
    if not config.REDIS_URL:
        logger.info("Monitor store: memory (monitors are lost on restart; set REDIS_URL to keep them).")
        return
    try:
        store = RedisStore(config.REDIS_URL)
        await store.ping()
    except Exception as exc:
        logger.error("Monitor store: Redis unreachable (%s); using memory.", exc)
        return
    _store = store


def store_name() -> str:
    return _store.name


# --- CRUD -----------------------------------------------------------------------

class NotOwner(Exception):
    pass


class LimitReached(Exception):
    pass


async def create(*, owner: str, url: str, interval_seconds: int, threshold_percent: float,
                 options: dict, webhook_url: str | None, webhook_secret: str | None,
                 base_url: str) -> Monitor:
    mine = [m for m in await _store.all() if m.owner == owner]
    if len(mine) >= config.MONITORS_PER_KEY:
        raise LimitReached(f"This API key already has {len(mine)} monitors "
                           f"(MONITORS_PER_KEY={config.MONITORS_PER_KEY}). Delete one first.")
    m = Monitor(monitor_id=secrets.token_urlsafe(9), owner=owner, url=url,
                interval_seconds=interval_seconds, threshold_percent=threshold_percent,
                options=options, webhook_url=webhook_url, webhook_secret=webhook_secret,
                base_url=base_url, next_run_at=time.time())  # first check: now
    await _store.save(m)
    return m


async def get_owned(monitor_id: str, owner: str) -> Monitor | None:
    m = await _store.get(monitor_id)
    if m is None:
        return None
    if m.owner != owner:
        raise NotOwner(monitor_id)
    return m


async def list_owned(owner: str) -> list[Monitor]:
    return sorted((m for m in await _store.all() if m.owner == owner), key=lambda m: m.created_at)


async def delete(monitor_id: str, owner: str) -> bool:
    m = await get_owned(monitor_id, owner)
    if m is None:
        return False
    await _store.delete(monitor_id)
    return True


async def count() -> int:
    return len(await _store.all())


# --- Checking ---------------------------------------------------------------------

async def _send(m: Monitor, payload: dict) -> None:
    if not m.webhook_url:
        return
    body = json.dumps(payload).encode()
    headers = {"Content-Type": "application/json", "User-Agent": "urltoscreenshot-monitor"}
    if m.webhook_secret:
        headers[config.WEBHOOK_HEADER] = jobs._sign(m.webhook_secret, body)
    try:
        async with httpx.AsyncClient(timeout=10) as client:
            await client.post(m.webhook_url, content=body, headers=headers)
    except Exception as exc:
        logger.warning("Monitor %s: webhook failed: %s", m.monitor_id, exc)


async def _share(m: Monitor, data: bytes, media_type: str) -> str:
    capture_id = await captures.save(data, media_type, m.url, m.owner)
    return f"{m.base_url}/c/{capture_id}.{captures.EXTENSIONS[media_type]}"


async def check(m: Monitor) -> dict:
    """Capture the page now, compare with the baseline, record and notify."""
    now = time.time()
    m.next_run_at = now + m.interval_seconds
    m.last_checked_at = now
    m.checks += 1
    opts = {**m.options, "url": m.url, "type": "png",
            "timeout": m.options.get("timeout", 30000)}
    try:
        if not browser_mod.is_ready():
            raise RuntimeError("browser not ready")
        async with browser_mod.get_semaphore():
            seen: dict = {}
            data, _ = await screenshot.capture(browser_mod.get_browser(), opts, seen)
        if seen.get("blocked"):
            # Comparing a block page with the real page would report a fake change.
            raise RuntimeError(f"site blocked automated access ({seen['blocked']})")
    except Exception as exc:
        m.consecutive_failures += 1
        m.last_error = str(exc).splitlines()[0][:300] or type(exc).__name__
        result = {"checked_at": _iso(now), "error": m.last_error}
        m.last_result = result
        await _store.save(m)
        if m.consecutive_failures == FAILING_AFTER:
            await _send(m, {"event": "monitor.failing", "monitor_id": m.monitor_id, "url": m.url,
                            "failures_in_a_row": m.consecutive_failures, "error": m.last_error,
                            "checked_at": _iso(now)})
        return result

    m.consecutive_failures = 0
    m.last_error = None
    baseline = await _store.get_baseline(m.monitor_id)
    if baseline is None:
        await _store.set_baseline(m.monitor_id, data)
        result = {"checked_at": _iso(now), "baseline": True, "changed": False,
                  "baseline_url": await _share(m, data, "image/png")}
        m.last_result = result
        await _store.save(m)
        return result

    res = await asyncio.to_thread(diff.compare, baseline, data)
    changed = res.changed_pixels > 0 and res.changed_percent >= m.threshold_percent
    result = {"checked_at": _iso(now), "changed": changed,
              "changed_percent": res.changed_percent, "threshold_percent": m.threshold_percent,
              "size_changed": res.before_size != res.after_size}
    if changed:
        result.update({
            "regions": res.regions[:20],
            "before": await _share(m, baseline, "image/png"),
            "after": await _share(m, data, "image/png"),
            "diff": await _share(m, res.image, "image/jpeg"),
            "previous_change_at": _iso(m.last_change_at),
        })
        m.changes += 1
        m.last_change_at = now
        await _store.set_baseline(m.monitor_id, data)
    m.last_result = result
    await _store.save(m)
    if changed:
        await _send(m, {"event": "monitor.changed", "monitor_id": m.monitor_id, "url": m.url, **result})
    return result


async def _loop() -> None:
    while True:
        try:
            await asyncio.sleep(config.MONITOR_TICK_SECONDS)
            if not browser_mod.is_ready():
                continue
            now = time.time()
            for m in await _store.all():
                if m.next_run_at <= now and await _store.claim(m.monitor_id, m.interval_seconds):
                    fresh = await _store.get(m.monitor_id)  # may have been deleted meanwhile
                    if fresh:
                        await check(fresh)
        except asyncio.CancelledError:
            raise
        except Exception:
            logger.exception("Monitor scheduler tick failed")


def start_scheduler() -> None:
    global _scheduler
    _scheduler = asyncio.create_task(_loop())


async def stop() -> None:
    if _scheduler:
        _scheduler.cancel()
    await _store.close()

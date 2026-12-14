"""Shareable capture links.

A stored capture gets a random, unguessable id and is served without auth at
/c/<id>.<ext>, so a link can be pasted into a PR, an issue or a chat. Anyone
with the link can open it until it expires (CAPTURE_TTL).

Captures go to Redis when REDIS_URL is set. Otherwise they stay in memory,
capped at CAPTURE_MEMORY_MB with the oldest evicted first.
"""
import logging
import secrets
import time
from collections import OrderedDict
from dataclasses import dataclass

from app import config

logger = logging.getLogger("urltoscreenshot.captures")

EXTENSIONS = {"image/jpeg": "jpg", "image/png": "png", "application/pdf": "pdf"}


@dataclass
class Capture:
    data: bytes
    media_type: str
    url: str
    created_at: float

    @property
    def expires_at(self) -> float:
        return self.created_at + config.CAPTURE_TTL_SECONDS


class MemoryStore:
    name = "memory"

    def __init__(self, max_bytes: int) -> None:
        self._items: OrderedDict[str, Capture] = OrderedDict()
        self._bytes = 0
        self._max = max_bytes

    async def save(self, capture_id: str, cap: Capture) -> None:
        if len(cap.data) > self._max:
            raise ValueError("capture is larger than CAPTURE_MEMORY_MB")
        self._items[capture_id] = cap
        self._bytes += len(cap.data)
        while self._bytes > self._max:
            _, old = self._items.popitem(last=False)
            self._bytes -= len(old.data)

    async def get(self, capture_id: str) -> Capture | None:
        cap = self._items.get(capture_id)
        if cap is not None and time.time() > cap.expires_at:
            self._items.pop(capture_id, None)
            self._bytes -= len(cap.data)
            return None
        return cap

    async def close(self) -> None:
        pass


class RedisStore:
    name = "redis"

    def __init__(self, url: str) -> None:
        import redis.asyncio as redis

        # Binary-safe client: image bytes must not be decoded.
        self._r = redis.from_url(url, decode_responses=False)
        self._prefix = f"{config.REDIS_PREFIX}capture:"

    async def ping(self) -> None:
        await self._r.ping()

    async def save(self, capture_id: str, cap: Capture) -> None:
        await self._r.hset(self._prefix + capture_id, mapping={
            "data": cap.data, "media_type": cap.media_type,
            "url": cap.url, "created_at": str(cap.created_at)})
        await self._r.expire(self._prefix + capture_id, config.CAPTURE_TTL_SECONDS)

    async def get(self, capture_id: str) -> Capture | None:
        h = await self._r.hgetall(self._prefix + capture_id)
        if not h:
            return None
        return Capture(data=h[b"data"], media_type=h[b"media_type"].decode(),
                       url=h[b"url"].decode(), created_at=float(h[b"created_at"]))

    async def close(self) -> None:
        await self._r.aclose()


_store: MemoryStore | RedisStore = MemoryStore(config.CAPTURE_MEMORY_MB * 1024 * 1024)


async def init_store() -> None:
    global _store
    if not config.REDIS_URL:
        return
    try:
        store = RedisStore(config.REDIS_URL)
        await store.ping()
    except Exception as exc:
        logger.error("Capture store: Redis unreachable (%s); using memory.", exc)
        return
    _store = store


async def close_store() -> None:
    await _store.close()


def store_name() -> str:
    return _store.name


def _is_id(capture_id: str) -> bool:
    return 16 <= len(capture_id) <= 64 and all(c.isalnum() or c in "-_" for c in capture_id)


async def save(data: bytes, media_type: str, url: str) -> str:
    capture_id = secrets.token_urlsafe(16)
    await _store.save(capture_id, Capture(data, media_type, url, time.time()))
    return capture_id


async def get(capture_id: str) -> Capture | None:
    """Look up a capture by id; accepts a full share link or "<id>.<ext>" too."""
    capture_id = capture_id.rstrip("/").rsplit("/", 1)[-1].split(".", 1)[0]
    if not _is_id(capture_id):
        return None
    return await _store.get(capture_id)


def base_url(request=None) -> str:
    if config.PUBLIC_URL:
        return config.PUBLIC_URL
    if request is not None:
        return str(request.base_url).rstrip("/")
    return ""


def link(capture_id: str, media_type: str, request=None) -> str:
    return f"{base_url(request)}/c/{capture_id}.{EXTENSIONS.get(media_type, 'bin')}"


async def share(data: bytes, media_type: str, url: str, request=None) -> dict:
    """Store a capture and describe it for an API response."""
    capture_id = await save(data, media_type, url)
    return {
        "capture_id": capture_id,
        "share_url": link(capture_id, media_type, request),
        "expires_at": time.strftime("%Y-%m-%dT%H:%M:%SZ",
                                    time.gmtime(time.time() + config.CAPTURE_TTL_SECONDS)),
    }

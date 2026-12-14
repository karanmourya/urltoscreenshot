"""Settings, all from environment variables, with defaults sized for Render's free tier.

Older deploys used PIXFORGE_* names (PIXFORGE_API_KEY, PIXFORGE_RATE_LIMIT...).
Those still work as a fallback, with a warning at startup, so renaming them
in your dashboard can happen whenever.
"""
import logging
import os

logger = logging.getLogger("urltoscreenshot.config")

# New name -> name used before the rename.
_LEGACY = {
    "API_KEYS": "PIXFORGE_API_KEY",
    "RATE_LIMIT": "PIXFORGE_RATE_LIMIT",
    "CONCURRENCY": "PIXFORGE_CONCURRENCY",
    "DEFAULT_WIDTH": "PIXFORGE_WIDTH",
    "DEFAULT_HEIGHT": "PIXFORGE_HEIGHT",
    "DEFAULT_TYPE": "PIXFORGE_TYPE",
    "DEFAULT_QUALITY": "PIXFORGE_QUALITY",
    "DEFAULT_TIMEOUT_MS": "PIXFORGE_TIMEOUT_MS",
    "JOB_TTL": "PIXFORGE_JOB_TTL",
    "REDIS_URL": "PIXFORGE_REDIS_URL",
    "DEBUG": "PIXFORGE_DEBUG",
}
LEGACY_IN_USE: list[str] = []  # logged at startup


def _env(name: str, default: str = "") -> str:
    value = os.getenv(name)
    if value is not None:
        return value
    for old in (_LEGACY.get(name), f"PIXFORGE_{name}"):
        if old and os.getenv(old) is not None:
            LEGACY_IN_USE.append(f"{old} -> {name}")
            return os.environ[old]
    return default


# API keys, comma-separated. Requests must send one of them as
# "Authorization: Bearer <key>" or "X-API-Key: <key>". No keys = every /v1 call
# is rejected, so a forgotten setting never leaves the service open.
API_KEYS = [k.strip() for k in _env("API_KEYS").split(",") if k.strip()]

# Requests per minute, per API key.
RATE_LIMIT_PER_MINUTE = int(_env("RATE_LIMIT", "10"))

# Include the real exception message in 500 responses. Development only: it
# can leak internal details.
DEBUG = _env("DEBUG").lower() in ("1", "true", "yes")

# At most N captures at once (a page costs 30-60 MB on top of ~200 MB Chromium).
MAX_CONCURRENCY = int(_env("CONCURRENCY", "1"))

# Default capture settings (callers can override per request).
DEFAULT_WIDTH = int(_env("DEFAULT_WIDTH", "1280"))
DEFAULT_HEIGHT = int(_env("DEFAULT_HEIGHT", "720"))
DEFAULT_TYPE = _env("DEFAULT_TYPE", "jpeg")  # jpeg | png
DEFAULT_QUALITY = int(_env("DEFAULT_QUALITY", "80"))  # 1-100, jpeg only
DEFAULT_TIMEOUT_MS = int(_env("DEFAULT_TIMEOUT_MS", "10000"))

# Async jobs expire after this many seconds.
JOB_TTL_SECONDS = int(_env("JOB_TTL", str(24 * 60 * 60)))

# Optional: keep async jobs in Redis (e.g. redis://localhost:6379/0) so they
# survive restarts and work across instances. Empty = in-memory store.
REDIS_URL = _env("REDIS_URL")

# Shareable capture links (/c/<id>) expire after this many seconds.
CAPTURE_TTL_SECONDS = int(_env("CAPTURE_TTL", str(24 * 60 * 60)))

# Without Redis, captures are kept in memory up to this size; the oldest go
# first. Keep it small on a 512 MB instance.
CAPTURE_MEMORY_MB = int(_env("CAPTURE_MEMORY_MB", "64"))

# Public base URL used in share links, e.g. https://shots.example.com.
# Render sets RENDER_EXTERNAL_URL itself; otherwise the request's host is used.
PUBLIC_URL = (os.environ.get("PUBLIC_URL") or os.environ.get("RENDER_EXTERNAL_URL") or "").rstrip("/")

# Page monitoring. Shortest allowed interval, how often the scheduler looks
# for due checks, and how many monitors one API key may have.
MONITOR_MIN_INTERVAL_SECONDS = int(_env("MONITOR_MIN_INTERVAL", "300"))
MONITOR_TICK_SECONDS = int(_env("MONITOR_TICK", "30"))
MONITORS_PER_KEY = int(_env("MONITORS_PER_KEY", "20"))

# Webhooks are signed with HMAC-SHA256 of the body, sent in this header.
WEBHOOK_HEADER = "X-Webhook-Signature"

# Prefix for Redis keys.
REDIS_PREFIX = "urltoscreenshot:"

# Chromium launch flags — tuned for low RAM on Render free.
CHROMIUM_ARGS = [
    "--no-sandbox",
    "--disable-setuid-sandbox",
    "--disable-dev-shm-usage",
    "--disable-gpu",
    "--disable-extensions",
    "--disable-background-networking",
    "--disable-sync",
    "--disable-default-apps",
    "--mute-audio",
    "--hide-scrollbars",
    "--no-first-run",
    "--no-zygote",
]

# Resource types we block to shrink payload + speed up capture.
BLOCKED_RESOURCE_TYPES = {"media", "font"}

# Max URLs per /batch request.
BATCH_MAX = 10

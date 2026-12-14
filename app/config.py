"""Pixforge configuration (env-driven, with sane free-tier defaults)."""
import os

PRODUCT_NAME = os.getenv("PIXFORGE_NAME", "Pixforge")
WEBHOOK_HEADER = f"X-{PRODUCT_NAME}-Signature"

# API keys, comma-separated. Requests must send one of them as
# "Authorization: Bearer <key>" or "X-API-Key: <key>". No keys = every /v1 call
# is rejected, so a forgotten setting never leaves the service open.
API_KEYS = [k.strip() for k in (os.getenv("PIXFORGE_API_KEYS")
                                or os.getenv("PIXFORGE_API_KEY", "")).split(",") if k.strip()]

# Rate limit: requests per minute, per caller key.
RATE_LIMIT_PER_MINUTE = int(os.getenv("PIXFORGE_RATE_LIMIT", "10"))

# Debug mode: include the real exception message in 500 responses (dev only).
# Never enable in production-facing deployments — it can leak internal details.
DEBUG = os.getenv("PIXFORGE_DEBUG", "").lower() in ("1", "true", "yes")

# Concurrency: at most N simultaneous screenshots (Render free has ~512MB RAM).
MAX_CONCURRENCY = int(os.getenv("PIXFORGE_CONCURRENCY", "1"))

# Default capture settings (consumer can override per request).
DEFAULT_WIDTH = int(os.getenv("PIXFORGE_WIDTH", "1280"))
DEFAULT_HEIGHT = int(os.getenv("PIXFORGE_HEIGHT", "720"))
DEFAULT_TYPE = os.getenv("PIXFORGE_TYPE", "jpeg")  # jpeg | png
DEFAULT_QUALITY = int(os.getenv("PIXFORGE_QUALITY", "80"))  # 1-100, jpeg only
DEFAULT_TIMEOUT_MS = int(os.getenv("PIXFORGE_TIMEOUT_MS", "10000"))

# Async jobs auto-expire after this many seconds (reference contract: 24h).
JOB_TTL_SECONDS = int(os.getenv("PIXFORGE_JOB_TTL", str(24 * 60 * 60)))

# Optional: keep async jobs in Redis (e.g. redis://localhost:6379/0) so they
# survive restarts and work across instances. Empty = in-memory store.
REDIS_URL = os.getenv("PIXFORGE_REDIS_URL", "")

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

# Max URLs per /batch request (reference contract).
BATCH_MAX = 10

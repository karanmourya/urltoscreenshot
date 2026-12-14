"""FastAPI app factory: lifespan (Chromium), rate limiter, exception wiring."""
import asyncio
import logging
import time
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from pydantic import ValidationError

from app import auth, browser, captures, config, errors, jobs, routes, screenshot
from app.auth import AuthError

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger("urltoscreenshot")


@asynccontextmanager
async def lifespan(app: FastAPI):
    for rename in config.LEGACY_IN_USE:
        logger.warning("Deprecated env var %s: rename it, the old name will go away.", rename)
    if not config.API_KEYS:
        logger.error("No API keys configured: every /v1 request will get 401. "
                     "Set API_KEYS (comma-separated).")
    await jobs.init_store()
    await captures.init_store()
    sweeper = asyncio.create_task(_background_sweep())
    await screenshot.load_devices()
    try:
        await browser.start_browser()
    except Exception:
        logger.exception("Chromium failed to start — service will return 503 until fixed.")
    try:
        yield
    finally:
        sweeper.cancel()
        await browser.stop_browser()
        await jobs.close_store()
        await captures.close_store()


def create_app() -> FastAPI:
    app = FastAPI(
        lifespan=lifespan,
        title="urltoscreenshot",
        version="2.0.0",
        description="Screenshots, PDFs, metadata, links and Markdown from any URL.\n\n"
                    "**Auth:** click **Authorize** and paste an API key. Clients send it as "
                    "`Authorization: Bearer <key>` or `X-API-Key: <key>`.",
    )
    app.add_middleware(
        CORSMiddleware,
        allow_origins=["*"], allow_methods=["*"], allow_headers=["*"],
    )

    # In-memory per-caller rate counter + X-RateLimit-* response headers.
    _rl_counters: dict[str, list] = {}  # key -> [used, window_start_epoch]
    _RL_WINDOW = 60

    @app.middleware("http")
    async def rate_limit(request: Request, call_next):
        if (request.url.path in ("/healthz", "/", "/docs", "/openapi.json", "/redoc")
                or request.url.path.startswith("/c/")):
            return await call_next(request)
        # Resolve + cache the caller key (require_auth is async).
        try:
            key = await auth.require_api_key(request)
        except AuthError:
            key = request.client.host if request.client else "anon"
        request.state._caller_key = key
        now = time.time()
        # Use a single mutable list [used, window_start] per key.
        slot = _rl_counters.get(key)
        if slot is None or now - slot[1] >= _RL_WINDOW:
            slot = [0, now]
            _rl_counters[key] = slot
        used, start = slot[0], slot[1]
        if used >= config.RATE_LIMIT_PER_MINUTE:
            reset = max(0, int(start + _RL_WINDOW - now))
            body = errors.error_response(
                429, "Rate limit exceeded. Slow down and retry after Retry-After seconds.")
            body.headers["Retry-After"] = str(reset)
            body.headers["X-RateLimit-Limit"] = str(config.RATE_LIMIT_PER_MINUTE)
            body.headers["X-RateLimit-Remaining"] = "0"
            body.headers["X-RateLimit-Reset"] = str(reset)
            return body
        slot[0] += 1  # mutate the stored list in place
        response = await call_next(request)
        response.headers["X-RateLimit-Limit"] = str(config.RATE_LIMIT_PER_MINUTE)
        response.headers["X-RateLimit-Remaining"] = str(
            max(0, config.RATE_LIMIT_PER_MINUTE - slot[0]))
        response.headers["X-RateLimit-Reset"] = str(
            max(0, int(start + _RL_WINDOW - now)))
        return response

    @app.exception_handler(AuthError)
    async def _auth_handler(request: Request, exc: AuthError):
        if not config.API_KEYS:
            return errors.error_response(401, "No API keys are configured on this server.", {
                "hint": "Set the API_KEYS environment variable and restart."})
        return errors.error_response(401, "Missing or invalid API key.", {
            "hint": "Send Authorization: Bearer <key> or X-API-Key: <key>."})

    @app.exception_handler(ValidationError)
    async def _validation_handler(request: Request, exc: ValidationError):
        details = [{"loc": list(e["loc"]), "msg": e["msg"]} for e in exc.errors()]
        return errors.error_response(400, "Invalid request parameters.", {"errors": details})

    @app.exception_handler(Exception)
    async def _unhandled(request: Request, exc: Exception):
        logger.exception("Unhandled error")
        return errors.server_error()

    app.include_router(routes.router)
    return app


async def _background_sweep():
    while True:
        await asyncio.sleep(1800)  # every 30 min
        await jobs.sweep_expired()


app = create_app()

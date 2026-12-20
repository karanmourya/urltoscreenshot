"""Core capture logic: validate options, open a context, screenshot, return bytes."""
import base64
import logging
import re
from contextlib import asynccontextmanager
from typing import Any

from playwright.async_api import Browser, async_playwright
from playwright.async_api import Error as PlaywrightError
from playwright.async_api import TimeoutError as PlaywrightTimeout

from app import browser as browser_mod, cleanup, config
from app import blocked as blocked_mod

logger = logging.getLogger("urltoscreenshot.screenshot")

_DEVICE_CACHE: dict = {}


async def load_devices() -> None:
    """Populate the device registry once at startup using the async API
    (safe inside the running asyncio loop). Presets are static."""
    global _DEVICE_CACHE
    async with async_playwright() as p:
        _DEVICE_CACHE = dict(p.devices)
    logger.info("Loaded %d device presets.", len(_DEVICE_CACHE))


def _devices() -> dict:
    return _DEVICE_CACHE


def list_devices() -> list[str]:
    return sorted(_DEVICE_CACHE.keys())


def _validate_url(url: str) -> None:
    if not isinstance(url, str) or not url:
        raise ValueError("url is required")
    if not (url.startswith("http://") or url.startswith("https://")):
        raise ValueError("url must be a valid http(s) URL")


_NET_ERRORS = {
    "ERR_SSL_PROTOCOL_ERROR": "the site doesn't speak HTTPS on that address; try http:// instead",
    "ERR_NAME_NOT_RESOLVED": "the domain name doesn't exist (DNS lookup failed)",
    "ERR_CONNECTION_REFUSED": "nothing is accepting connections at that address",
    "ERR_CONNECTION_TIMED_OUT": "the connection timed out",
    "ERR_CONNECTION_RESET": "the site closed the connection",
    "ERR_CONNECTION_CLOSED": "the site closed the connection",
    "ERR_ADDRESS_UNREACHABLE": "the address is unreachable",
    "ERR_INTERNET_DISCONNECTED": "the server has no internet connection",
    "ERR_TOO_MANY_REDIRECTS": "the site redirects in a loop",
    "ERR_EMPTY_RESPONSE": "the site sent an empty response",
}


def _net_error(message: str, url: str) -> str | None:
    """Turn a Chromium net::ERR_* failure into a readable reason, else None."""
    m = re.search(r"net::(ERR_[A-Z_]+)", message)
    if not m:
        return None
    code = m.group(1)
    if code.startswith("ERR_CERT_"):
        why = "the site's HTTPS certificate is invalid"
    else:
        why = _NET_ERRORS.get(code, "the page could not be loaded")
    return f"Couldn't load {url}: {why} ({code})."


@asynccontextmanager
async def open_page(browser: Browser, opts: dict, *,
                    blocked_types: set[str] | frozenset[str] = config.BLOCKED_RESOURCE_TYPES):
    """Open an isolated context, load opts["url"], yield (page, response).

    Shared by every endpoint that needs a loaded page (screenshots, PDFs,
    metadata, links, markdown) so viewport, device, dark-mode and request
    blocking behave the same everywhere. The context is always closed.
    """
    _validate_url(opts["url"])

    context_kwargs: dict[str, Any] = {}

    # Device emulation overrides explicit width/height when present.
    device_name = opts.get("emulate_device")
    if device_name:
        preset = _devices().get(device_name)
        if preset is None:
            raise ValueError(f"unknown device: {device_name}")
        context_kwargs.update(preset)

    context_kwargs.setdefault("viewport", {
        "width": int(opts.get("width") or config.DEFAULT_WIDTH),
        "height": int(opts.get("height") or config.DEFAULT_HEIGHT),
    })
    if opts.get("mobile"):
        context_kwargs.setdefault("is_mobile", True)
    if opts.get("scale") is not None:
        context_kwargs.setdefault("device_scale_factor", float(opts["scale"]))

    context = await browser.new_context(**context_kwargs)
    try:
        page = await context.new_page()

        # Request blocking: heavy resource types we don't need for this
        # endpoint, plus ad / consent-manager hosts when asked to.
        blocked_hosts = cleanup.blocked_domains(opts)
        if blocked_types or blocked_hosts:
            async def _route(route):
                req = route.request
                if (req.resource_type in blocked_types
                        or cleanup.is_blocked_url(req.url, blocked_hosts)):
                    await route.abort()
                else:
                    await route.continue_()
            await page.route("**/*", _route)

        if opts.get("dark_mode"):
            await page.emulate_media(color_scheme="dark")

        try:
            response = await page.goto(
                opts["url"],
                wait_until=opts.get("wait_until", "networkidle"),
                timeout=int(opts.get("timeout", config.DEFAULT_TIMEOUT_MS)),
            )
        except PlaywrightError as e:
            # A network failure (bad scheme, unknown host, refused connection)
            # is a problem with the URL, not the server: say what happened.
            reason = _net_error(str(e), opts["url"])
            if reason is None:
                raise
            raise ValueError(reason) from e
        if opts.get("delay"):
            await page.wait_for_timeout(int(opts["delay"]))
        await cleanup.clean_page(page, opts)

        yield page, response
    finally:
        await context.close()


async def capture(browser: Browser, opts: dict, info: dict | None = None) -> tuple[bytes, str]:
    """Load the page and screenshot it. Returns (image bytes, media type).

    Pass a dict as info to learn whether the site served a block page:
    info["blocked"] is a short reason, or None.
    """
    async with open_page(browser, opts) as (page, response):
        if info is not None:
            info["blocked"] = await blocked_mod.detect(page, response)
        shot_kwargs: dict[str, Any] = {"full_page": bool(opts.get("full_page", False))}
        img_type = (opts.get("type") or config.DEFAULT_TYPE).lower()
        if img_type == "png":
            shot_kwargs["type"] = "png"
            media_type = "image/png"
        else:
            shot_kwargs["type"] = "jpeg"
            shot_kwargs["quality"] = int(opts.get("quality", config.DEFAULT_QUALITY))
            media_type = "image/jpeg"

        selector = opts.get("selector")
        if selector:
            data = await _capture_element(page, selector, shot_kwargs, opts)
        else:
            data = await page.screenshot(**shot_kwargs)
    return data, media_type


async def _capture_element(page, selector: str, shot_kwargs: dict, opts: dict) -> bytes:
    """Screenshot the first visible element matching a CSS selector."""
    shot_kwargs = {k: v for k, v in shot_kwargs.items() if k != "full_page"}
    wait_ms = min(5000, int(opts.get("timeout", config.DEFAULT_TIMEOUT_MS)))
    # Skip hidden matches (e.g. a mobile-only copy of the same element).
    locator = page.locator(f"{selector} >> visible=true").first
    try:
        await locator.wait_for(state="visible", timeout=wait_ms)
    except PlaywrightTimeout:
        raise ValueError(f"selector matched no visible element: {selector}")
    except PlaywrightError as e:
        # Malformed selectors surface here ("Unexpected token ...").
        raise ValueError(f"invalid selector: {selector}") from e
    return await locator.screenshot(**shot_kwargs)


async def render_pdf(browser: Browser, opts: dict) -> bytes:
    """Load the page and print it to PDF. Fonts are kept: they matter in print."""
    async with open_page(browser, opts, blocked_types={"media"}) as (page, _response):
        pdf_kwargs: dict[str, Any] = {
            "format": opts.get("format", "A4"),
            "landscape": bool(opts.get("landscape", False)),
        }
        if opts.get("margin"):
            pdf_kwargs["margin"] = opts["margin"]
        return await page.pdf(**pdf_kwargs)


async def capture_to_result(opts: dict) -> dict:
    """Capture and wrap in the JSON-ish result dict used by /json + batch + jobs."""
    sem = browser_mod.get_semaphore()
    async with sem:
        info: dict = {}
        data, media_type = await capture(browser_mod.get_browser(), opts, info)
    return {
        "blocked": info.get("blocked"),
        "image": base64.b64encode(data).decode(),
        "url": opts["url"],
        "media_type": media_type,
        "options": {k: opts.get(k) for k in (
            "width", "height", "type", "quality", "full_page",
            "dark_mode", "emulate_device", "mobile", "scale",
            "delay", "wait_until", "timeout", "selector",
            "block_ads", "hide_banners",
        )},
    }

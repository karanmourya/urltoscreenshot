"""MCP server: the same captures, as tools any MCP client can call.

Served over Streamable HTTP at /mcp on the same app, so an agent that has no
browser of its own (a chat app, a cloud sandbox, CI) can see and read pages
through your deployment. Auth is the usual API key; see main.py.
"""
import functools
import inspect
import io
import json
from typing import Annotated, Any, Literal

from PIL import Image as PILImage
from playwright.async_api import Error as PlaywrightError
from playwright.async_api import TimeoutError as PlaywrightTimeout
from pydantic import Field, ValidationError

from mcp.server.mcpserver import Context, Image, MCPServer
from mcp.server.mcpserver.exceptions import ToolError
from mcp.server.transport_security import TransportSecuritySettings

from app import browser as browser_mod, captures, config, diff, extract, monitors, screenshot
from app import blocked
from app.models import MonitorRequest, ScreenshotOptions

INSTRUCTIONS = """\
Tools for looking at and reading web pages through a real Chromium browser.
- screenshot: see a page. Returns the image plus a public share link.
- read_page: a page as clean Markdown, for reading or summarising.
- page_metadata / page_links: title, Open Graph tags, favicon; every link.
- compare_pages: what changed between two pages, or a page now vs an earlier
  capture. Returns percent changed, changed regions and a marked-up image.
- save_pdf: a PDF of the page, as a share link.
- delete_share_link: take a share link down now (only links made with the
  same API key).
- watch_page / list_monitors / stop_monitor: check a page on a schedule and
  call a webhook when it changes visually.
Share links are public to anyone who has them and expire after 24 hours.
Put them in pull requests, issues or messages so people can see what you saw.
"""

mcp = MCPServer(name="urltoscreenshot", instructions=INSTRUCTIONS)

# Inline images are resized to keep them cheap for the model to look at. The
# share link always has the full-resolution capture.
INLINE_MAX_WIDTH = 1024
INLINE_MAX_HEIGHT = 2048

Url = Annotated[str, Field(description="Page to load, http:// or https://")]
WaitUntil = Literal["load", "domcontentloaded", "networkidle"]


def _request(ctx: Context):
    try:
        return ctx.request_context.request
    except Exception:
        return None


def _ready() -> None:
    if not browser_mod.is_ready():
        raise ToolError("The browser is still starting. Retry in a few seconds.")


def _explained(fn):
    """Turn expected failures into a message the model can act on. Anything
    else is a crash: the model only sees "Error executing tool"."""
    @functools.wraps(fn)
    async def wrapper(*args, **kwargs):
        ctx = next((v for v in kwargs.values() if isinstance(v, Context)), None)
        req = _request(ctx) if ctx else None
        wait = getattr(getattr(req, "state", None), "mcp_rate_limited", None)
        if wait is not None:
            raise ToolError(f"Rate limit reached for this API key. Wait {wait} seconds, then retry.")
        try:
            return await fn(*args, **kwargs)
        except ValidationError as e:
            raise ToolError("; ".join(err["msg"].removeprefix("Value error, ") for err in e.errors()))
        except PlaywrightTimeout:
            raise ToolError("The page took too long to load. Try wait_until='load' or "
                            "'domcontentloaded', or check that the URL is reachable.")
        except PlaywrightError as e:
            raise ToolError("The browser couldn't load the page: " + str(e).splitlines()[0])
        except ValueError as e:
            raise ToolError(str(e))
    # Tool descriptions come from docstrings; drop their source indentation.
    wrapper.__doc__ = " ".join(inspect.cleandoc(fn.__doc__ or "").split("\n"))
    return wrapper


def _inline(data: bytes) -> tuple[Image, bool]:
    """Downscale for the model; crop very tall pages. Returns (image, cropped)."""
    img = PILImage.open(io.BytesIO(data)).convert("RGB")
    if img.width > INLINE_MAX_WIDTH:
        img = img.resize((INLINE_MAX_WIDTH, round(img.height * INLINE_MAX_WIDTH / img.width)),
                         PILImage.LANCZOS)
    cropped = img.height > INLINE_MAX_HEIGHT
    if cropped:
        img = img.crop((0, 0, img.width, INLINE_MAX_HEIGHT))
    out = io.BytesIO()
    img.save(out, "JPEG", quality=80)
    return Image(data=out.getvalue(), format="jpeg"), cropped


def _opts(**kwargs: Any) -> dict:
    """Validate through the same model the REST API uses."""
    return ScreenshotOptions(**{k: v for k, v in kwargs.items() if v is not None}).to_opts()


@mcp.tool(title="Screenshot a web page")
@_explained
async def screenshot_page(
    ctx: Context,
    url: Url,
    full_page: Annotated[bool, Field(description="Capture the whole scroll height")] = False,
    width: Annotated[int, Field(ge=200, le=3840)] = 1280,
    height: Annotated[int, Field(ge=200, le=2160)] = 800,
    device: Annotated[str | None, Field(description='Emulate a device, e.g. "iPhone 15 Pro", "Pixel 7", "iPad Pro 11"')] = None,
    dark_mode: bool = False,
    hide_banners: Annotated[bool, Field(description="Remove cookie and consent pop-ups")] = True,
    block_ads: Annotated[bool, Field(description="Block ad networks and hide ad slots")] = True,
    selector: Annotated[str | None, Field(description="CSS selector: capture only this element")] = None,
    delay_ms: Annotated[int, Field(ge=0, le=15000, description="Extra wait after load")] = 0,
    wait_until: WaitUntil = "networkidle",
) -> list:
    """Load a page in Chromium and screenshot it. Returns the image and a
    public share link to the full-resolution capture."""
    _ready()
    opts = _opts(url=url, full_page=full_page, width=width, height=height,
                 emulate_device=device, dark_mode=dark_mode, hide_banners=hide_banners,
                 block_ads=block_ads, selector=selector, delay=delay_ms,
                 wait_until=wait_until, type="png", timeout=30000)
    async with browser_mod.get_semaphore():
        seen: dict = {}
        data, media_type = await screenshot.capture(browser_mod.get_browser(), opts, seen)
    info = await captures.share(data, media_type, url, _request(ctx))
    image, cropped = _inline(data)
    w, h = PILImage.open(io.BytesIO(data)).size
    note = (f"Captured {url} at {w}x{h}px.\n"
            f"Full size: {info['share_url']} (capture_id {info['capture_id']}, "
            f"expires {info['expires_at']}).")
    if seen.get("blocked"):
        note = "WARNING: " + blocked.message(seen["blocked"]) + "\n" + note
    if cropped:
        note += f"\nThe image above is cropped to the top {INLINE_MAX_HEIGHT}px; the link has the whole page."
    return [image, note]


@mcp.tool(title="Read a web page as Markdown")
@_explained
async def read_page(
    ctx: Context,
    url: Url,
    main_only: Annotated[bool, Field(description="Only the main content: drop nav, header, footer, sidebars")] = True,
    max_chars: Annotated[int, Field(ge=1000, le=200000)] = 30000,
    block_ads: bool = True,
    wait_until: WaitUntil = "networkidle",
) -> str:
    """Load a page and return its content as clean Markdown, with the title
    and word count. Rendered by a real browser, so JavaScript pages work."""
    _ready()
    opts = _opts(url=url, block_ads=block_ads, wait_until=wait_until, timeout=30000)
    async with browser_mod.get_semaphore():
        data = await extract.get_markdown(browser_mod.get_browser(), opts,
                                          main_only=main_only, images=True)
    md = data.get("markdown", "")
    head = f"# {data.get('title') or url}\nSource: {data.get('final_url') or url} · {data.get('word_count', 0)} words\n\n"
    if len(md) > max_chars:
        md = md[:max_chars] + f"\n\n[Truncated at {max_chars} characters. Raise max_chars for more.]"
    return head + md


@mcp.tool(title="Get page metadata")
@_explained
async def page_metadata(
    ctx: Context, url: Url, wait_until: WaitUntil = "networkidle") -> dict:
    """Title, description, canonical URL, language, Open Graph and Twitter
    tags, icons and favicon of a page."""
    _ready()
    opts = _opts(url=url, wait_until=wait_until, timeout=30000)
    async with browser_mod.get_semaphore():
        return await extract.get_metadata(browser_mod.get_browser(), opts)


@mcp.tool(title="List the links on a page")
@_explained
async def page_links(
    ctx: Context,
    url: Url,
    scope: Literal["all", "internal", "external"] = "all",
    limit: Annotated[int, Field(ge=1, le=2000)] = 300,
    wait_until: WaitUntil = "networkidle",
) -> dict:
    """Every link on a page with its text and whether it is internal or
    external."""
    _ready()
    opts = _opts(url=url, wait_until=wait_until, timeout=30000)
    async with browser_mod.get_semaphore():
        data = await extract.get_links(browser_mod.get_browser(), opts, scope=scope)
    if len(data.get("links", [])) > limit:
        data["links"] = data["links"][:limit]
        data["truncated"] = True
    return data


@mcp.tool(title="Compare two pages visually")
@_explained
async def compare_pages(
    ctx: Context,
    before: Annotated[str, Field(description="URL to capture now, or a capture_id / share link from an earlier screenshot")],
    after: Annotated[str, Field(description="URL to capture now, or a capture_id / share link from an earlier screenshot")],
    full_page: bool = False,
    width: Annotated[int, Field(ge=200, le=3840)] = 1280,
    height: Annotated[int, Field(ge=200, le=2160)] = 800,
    device: Annotated[str | None, Field(description='Emulate a device, e.g. "iPhone 15 Pro"')] = None,
    hide_banners: bool = True,
    block_ads: bool = True,
    delay_ms: Annotated[int, Field(ge=0, le=15000)] = 0,
    threshold: Annotated[int, Field(ge=0, le=255, description="How different a pixel must be to count (default ignores rendering noise)")] = 40,
) -> list:
    """Compare two pages, e.g. a preview deploy vs production, or a page now
    vs an earlier capture. Returns the marked-up diff image (changes in red,
    boxed) and a summary with percent changed, changed regions and share
    links to the before, after and diff images."""
    _ready()
    opts = _opts(url="https://placeholder.invalid", full_page=full_page, width=width,
                 height=height, emulate_device=device, hide_banners=hide_banners,
                 block_ads=block_ads, delay=delay_ms, timeout=30000)
    opts.pop("url")
    result = await diff.run(before, after, opts, threshold, _request(ctx))
    diff_cap = await captures.get(result["diff"]["capture_id"])
    summary = {k: result[k] for k in ("changed", "changed_percent", "size_changed",
                                      "truncated", "regions")}
    summary["regions"] = summary["regions"][:15]
    summary["links"] = {"before": result["before"]["share_url"],
                        "after": result["after"]["share_url"],
                        "diff": result["diff"]["share_url"]}
    summary["capture_ids"] = {"before": result["before"]["capture_id"],
                              "after": result["after"]["capture_id"]}
    text = json.dumps(summary, indent=1)
    for name in ("before", "after"):
        if result[name].get("blocked"):
            text = f"WARNING ({name}): " + blocked.message(result[name]["blocked"]) + "\n" + text
    if diff_cap is None:
        return [text]
    image, _ = _inline(diff_cap.data)
    return [image, text]


@mcp.tool(title="Save a page as PDF")
@_explained
async def save_pdf(
    ctx: Context,
    url: Url,
    format: Literal["A4", "Letter", "Legal", "A3", "Tabloid"] = "A4",
    landscape: bool = False,
    hide_banners: bool = True,
    block_ads: bool = True,
) -> str:
    """Print a page to PDF and return a public share link to it."""
    _ready()
    opts = _opts(url=url, hide_banners=hide_banners, block_ads=block_ads, timeout=30000)
    opts.update(format=format, landscape=landscape)
    async with browser_mod.get_semaphore():
        data = await screenshot.render_pdf(browser_mod.get_browser(), opts)
    info = await captures.share(data, "application/pdf", url, _request(ctx))
    return f"PDF of {url} ({len(data) // 1024} KB): {info['share_url']} (expires {info['expires_at']})"


@mcp.tool(title="Delete a share link")
@_explained
async def delete_share_link(
    ctx: Context,
    links: Annotated[list[str], Field(min_length=1, max_length=50, description="Share links (https://…/c/<id>.png) or capture IDs to take down")],
) -> str:
    """Take share links down now, so they stop working before they expire.
    Use when the user asks to delete, remove, revoke or take down a capture
    or link. Only links created with the same API key can be deleted."""
    owner = captures.owner_of(_request(ctx))
    lines = []
    for value in links:
        try:
            ok = await captures.delete(value, owner)
            lines.append(f"{value}: deleted" if ok else f"{value}: not found (already deleted or expired)")
        except captures.NotOwner:
            lines.append(f"{value}: not deleted, it was created with a different API key")
    return "\n".join(lines)


@mcp.tool(title="Watch a page for changes")
@_explained
async def watch_page(
    ctx: Context,
    url: Annotated[str, Field(description="Page to watch (http or https)")],
    interval_minutes: Annotated[float, Field(ge=1, le=10080, description="How often to check. Minimum 5 by default")] = 60,
    webhook_url: Annotated[str | None, Field(description="Called (POST JSON, event monitor.changed) when the page changes")] = None,
    webhook_secret: Annotated[str | None, Field(description="Signs each webhook: HMAC-SHA256 in X-Webhook-Signature")] = None,
    threshold_percent: Annotated[float, Field(ge=0, le=100, description="Percent of pixels that must change; 0 = any real change")] = 0,
    width: Annotated[int, Field(ge=320, le=3840)] = 1280,
    full_page: bool = False,
    selector: Annotated[str | None, Field(description="Watch only this element, e.g. '#price'")] = None,
) -> str:
    """Watch a page: screenshot it every interval_minutes and compare with
    the previous capture. When it changes, the webhook gets the percent
    changed, the changed regions and before/after/diff share links. Without
    a webhook, read results later with list_monitors. Cookie banners and ads
    are hidden so they don't count as changes. Checks only run while the
    server is awake (see the server's README)."""
    req = MonitorRequest(url=url, interval_minutes=interval_minutes, threshold_percent=threshold_percent,
                         webhook_url=webhook_url, webhook_secret=webhook_secret,
                         options={"width": width, "full_page": full_page, "selector": selector,
                                  "hide_banners": True, "block_ads": True})
    interval = int(req.interval_minutes * 60)
    if interval < config.MONITOR_MIN_INTERVAL_SECONDS:
        raise ValueError(f"interval_minutes must be at least {config.MONITOR_MIN_INTERVAL_SECONDS / 60:g}.")
    request = _request(ctx)
    try:
        m = await monitors.create(owner=captures.owner_of(request), url=req.url, interval_seconds=interval,
                                  threshold_percent=req.threshold_percent, options=req.capture_opts(),
                                  webhook_url=req.webhook_url, webhook_secret=req.webhook_secret,
                                  base_url=captures.base_url(request))
    except monitors.LimitReached as e:
        raise ValueError(str(e))
    note = (f"Changes will be POSTed to {webhook_url}." if webhook_url
            else "No webhook: check results with list_monitors.")
    return (f"Watching {url} every {req.interval_minutes:g} min. Monitor ID: {m.monitor_id}. "
            f"The first check (the baseline) runs within a minute. {note}")


@mcp.tool(title="List monitors")
@_explained
async def list_monitors(ctx: Context) -> str:
    """Pages being watched with this API key: status, number of checks and
    changes, and the last result (with diff links when it changed)."""
    items = await monitors.list_owned(captures.owner_of(_request(ctx)))
    if not items:
        return "No monitors. Create one with watch_page."
    return json.dumps([monitors.public_view(m) for m in items], indent=1)


@mcp.tool(title="Stop watching a page")
@_explained
async def stop_monitor(
    ctx: Context,
    monitor_id: Annotated[str, Field(description="From watch_page or list_monitors")],
) -> str:
    """Delete a monitor so the page is no longer checked."""
    try:
        ok = await monitors.delete(monitor_id, captures.owner_of(_request(ctx)))
    except monitors.NotOwner:
        raise ValueError("That monitor was created with a different API key.")
    return f"Stopped monitor {monitor_id}." if ok else f"No monitor {monitor_id} (already stopped?)."


@mcp.tool(title="List device presets")
@_explained
async def list_devices(ctx: Context) -> list[str]:
    """Names accepted by the device parameter (iPhone, Pixel, iPad, Galaxy…)."""
    return screenshot.list_devices()


def http_app():
    """The Streamable HTTP app. Stateless JSON mode: no session to lose when
    a free instance sleeps, and any instance can answer any request.

    DNS-rebinding protection is off on purpose: it guards servers without
    auth, and every /mcp request here needs an API key (checked in main.py).
    Leaving it on would reject every Host other than localhost."""
    return mcp.streamable_http_app(
        streamable_http_path="/mcp",
        stateless_http=True,
        json_response=True,
        transport_security=TransportSecuritySettings(enable_dns_rebinding_protection=False),
    )

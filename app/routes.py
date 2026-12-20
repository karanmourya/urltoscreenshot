"""All HTTP routes."""
import asyncio
import base64
import hmac
import json
import logging
import time
from pathlib import Path
from typing import Optional

from fastapi import APIRouter, Depends, Query, Request, Response, Security
from fastapi.responses import FileResponse, JSONResponse
from playwright.async_api import TimeoutError as PlaywrightTimeout

from fastapi import HTTPException

from app import auth, browser as browser_mod, captures, config, diff, errors, extract, jobs, monitors, screenshot
from app.models import AsyncRequest, BatchRequest, DiffRequest, MonitorRequest, ScreenshotOptions

logger = logging.getLogger("urltoscreenshot.routes")

router = APIRouter()


# Every /v1 route depends on this; the rate limiter calls it directly too.
require_auth = auth.api_key_dependency


@router.get("/v1/screenshots/image")
async def screenshot_image(
    request: Request,
    url: str = Query(...),
    width: Optional[int] = None,
    height: Optional[int] = None,
    type: str = Query(config.DEFAULT_TYPE),
    quality: int = Query(config.DEFAULT_QUALITY),
    full_page: bool = False,
    dark_mode: bool = False,
    emulate_device: Optional[str] = None,
    mobile: bool = False,
    scale: Optional[float] = None,
    delay: int = 0,
    wait_until: str = "networkidle",
    timeout: int = config.DEFAULT_TIMEOUT_MS,
    selector: Optional[str] = None,
    block_ads: bool = False,
    hide_banners: bool = False,
    share: bool = Query(False, description="Also store the capture and return a public link"),
    _auth: str = Depends(require_auth),
):
    if not browser_mod.is_ready():
        return errors.unavailable()
    opts = ScreenshotOptions(url=url, width=width, height=height, type=type,
                             quality=quality, full_page=full_page, dark_mode=dark_mode,
                             emulate_device=emulate_device, mobile=mobile, scale=scale,
                             delay=delay, wait_until=wait_until, timeout=timeout,
                             selector=selector, block_ads=block_ads,
                             hide_banners=hide_banners).to_opts()
    try:
        sem = browser_mod.get_semaphore()
        async with sem:
            info: dict = {}
            data, media_type = await screenshot.capture(browser_mod.get_browser(), opts, info)
    except ValueError as e:
        return errors.bad_request(str(e), {"param": "options", "reason": str(e)})
    except PlaywrightTimeout:
        return errors.timeout()
    except Exception as e:
        logger.exception("capture failed")
        detail = {"error": str(e)} if config.DEBUG else None
        return errors.server_error(details=detail)
    response = await _bytes_response(data, media_type, opts["url"], share, request)
    if info.get("blocked"):
        response.headers["X-Blocked"] = info["blocked"]
    return response


async def _bytes_response(data: bytes, media_type: str, url: str, share: bool,
                          request: Request) -> Response:
    """Return the file; with share=true, also store it and link it in headers."""
    response = Response(content=data, media_type=media_type)
    if share:
        info = await captures.share(data, media_type, url, request)
        response.headers["X-Capture-Id"] = info["capture_id"]
        response.headers["X-Share-URL"] = info["share_url"]
        response.headers["X-Share-Expires"] = info["expires_at"]
    return response


@router.get("/v1/screenshots/json")
async def screenshot_json(
    request: Request,
    url: str = Query(...),
    width: Optional[int] = None,
    height: Optional[int] = None,
    type: str = Query(config.DEFAULT_TYPE),
    quality: int = Query(config.DEFAULT_QUALITY),
    full_page: bool = False,
    dark_mode: bool = False,
    emulate_device: Optional[str] = None,
    mobile: bool = False,
    scale: Optional[float] = None,
    delay: int = 0,
    wait_until: str = "networkidle",
    timeout: int = config.DEFAULT_TIMEOUT_MS,
    selector: Optional[str] = None,
    block_ads: bool = False,
    hide_banners: bool = False,
    share: bool = Query(False, description="Also store the capture and return a public link"),
    _auth: str = Depends(require_auth),
):
    if not browser_mod.is_ready():
        return errors.unavailable()
    opts = ScreenshotOptions(url=url, width=width, height=height, type=type,
                             quality=quality, full_page=full_page, dark_mode=dark_mode,
                             emulate_device=emulate_device, mobile=mobile, scale=scale,
                             delay=delay, wait_until=wait_until, timeout=timeout,
                             selector=selector, block_ads=block_ads,
                             hide_banners=hide_banners).to_opts()
    try:
        result = await screenshot.capture_to_result(opts)
    except ValueError as e:
        return errors.bad_request(str(e), {"param": "options", "reason": str(e)})
    except PlaywrightTimeout:
        return errors.timeout()
    except Exception as e:
        logger.exception("capture failed")
        detail = {"error": str(e)} if config.DEBUG else None
        return errors.server_error(details=detail)
    if share:
        result.update(await captures.share(base64.b64decode(result["image"]),
                                           result["media_type"], opts["url"], request))
    return JSONResponse(result)


@router.get("/v1/pdf")
async def pdf_route(
    request: Request,
    url: str = Query(...),
    format: str = "A4",
    landscape: bool = False,
    width: Optional[int] = None,
    height: Optional[int] = None,
    dark_mode: bool = False,
    emulate_device: Optional[str] = None,
    wait_until: str = "networkidle",
    timeout: int = config.DEFAULT_TIMEOUT_MS,
    block_ads: bool = False,
    hide_banners: bool = False,
    share: bool = Query(False, description="Also store the PDF and return a public link"),
    _auth: str = Depends(require_auth),
):
    if not browser_mod.is_ready():
        return errors.unavailable()
    opts = {"url": url, "format": format, "landscape": landscape,
            "dark_mode": dark_mode, "emulate_device": emulate_device,
            "wait_until": wait_until, "timeout": timeout,
            "block_ads": block_ads, "hide_banners": hide_banners}
    if width: opts["width"] = width
    if height: opts["height"] = height
    try:
        sem = browser_mod.get_semaphore()
        async with sem:
            data = await screenshot.render_pdf(browser_mod.get_browser(), opts)
    except ValueError as e:
        return errors.bad_request(str(e), {"param": "options"})
    except PlaywrightTimeout:
        return errors.timeout()
    except Exception as e:
        logger.exception("pdf failed")
        detail = {"error": str(e)} if config.DEBUG else None
        return errors.server_error(details=detail)
    return await _bytes_response(data, "application/pdf", url, share, request)


@router.post("/v1/batch")
async def batch_route(req: BatchRequest, request: Request,
                      _auth: str = Depends(require_auth)):
    if not browser_mod.is_ready():
        return errors.unavailable()
    results = []
    successful = 0
    failed = 0
    for item in req.requests:
        try:
            res = await screenshot.capture_to_result(item.to_opts())
            results.append({"image": res["image"], "url": res["url"], "error": None})
            successful += 1
        except Exception as e:
            results.append({"image": None, "url": item.url, "error": str(e)})
            failed += 1
    return JSONResponse({
        "total": len(req.requests),
        "successful": successful,
        "failed": failed,
        "results": results,
    })


@router.post("/v1/async/screenshots/image")
async def async_image(req: AsyncRequest, request: Request,
                      _auth: str = Depends(require_auth)):
    if not browser_mod.is_ready():
        return errors.unavailable()
    job = await jobs.create_job(req.url, req.webhook_url, req.webhook_secret)
    opts = ScreenshotOptions(url=req.url, **(req.options or {})).to_opts()
    asyncio.create_task(_run_job(job.job_id, opts))
    return JSONResponse({
        "job_id": job.job_id,
        "access_token": job.access_token,
        "status": "pending",
        "status_url": f"/v1/jobs/{job.job_id}",
        "created_at": _iso(job.created_at),
    }, status_code=202)


async def _run_job(job_id: str, opts: dict) -> None:
    job = await jobs.get_job(job_id)
    if job is None:
        return
    job.status = "processing"
    await jobs.save_job(job)
    try:
        result = await screenshot.capture_to_result(opts)
        job.result = result
        job.status = "completed"
    except Exception as e:
        job.error = str(e)
        job.status = "failed"
    job.finished_at = jobs._now()
    await jobs.save_job(job)
    await jobs.fire_webhook(job)


def _iso(ts: float) -> str:
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(ts))


@router.get("/v1/jobs/{job_id}",
            # For /docs only: lets Swagger send a job access_token or an API key.
            dependencies=[Security(auth.bearer_scheme), Security(auth.header_scheme)])
async def job_status(job_id: str, request: Request):
    job = await jobs.get_job(job_id)
    if job is None:
        return errors.not_found("Job not found or expired (jobs expire after 24h).")
    # The job id travels in URLs and logs, so it is not a secret: require the
    # job's own access_token or a valid API key. The access_token only works
    # here, for this one job; it is not an API key.
    token = auth.presented_key(request)
    if not token:
        return errors.error_response(401, "Missing or invalid authentication.", {
            "hint": "Send Authorization: Bearer <access_token> from job creation, or an API key."})
    if not (hmac.compare_digest(token, job.access_token) or auth.is_valid_key(token)):
        return errors.forbidden()
    return JSONResponse(jobs.public_view(job))


# --- Page data extraction (metadata, links, markdown) -----------------------

def _extract_opts(url: str, wait_until: str, timeout: int, delay: int,
                  block_ads: bool) -> dict:
    # Reuse ScreenshotOptions for the shared url / wait_until validation.
    return ScreenshotOptions(url=url, wait_until=wait_until, timeout=timeout,
                             delay=delay, block_ads=block_ads).to_opts()


async def _run_extract(fn, opts: dict, **kwargs):
    if not browser_mod.is_ready():
        return errors.unavailable()
    try:
        async with browser_mod.get_semaphore():
            data = await fn(browser_mod.get_browser(), opts, **kwargs)
    except ValueError as e:
        return errors.bad_request(str(e), {"param": "options", "reason": str(e)})
    except PlaywrightTimeout:
        return errors.timeout()
    except Exception as e:
        logger.exception("extraction failed")
        detail = {"error": str(e)} if config.DEBUG else None
        return errors.server_error(details=detail)
    return JSONResponse(data)


@router.get("/v1/metadata")
async def metadata_route(
    request: Request,
    url: str = Query(...),
    wait_until: str = "networkidle",
    timeout: int = config.DEFAULT_TIMEOUT_MS,
    delay: int = 0,
    block_ads: bool = False,
    _auth: str = Depends(require_auth),
):
    """Title, description, canonical URL, Open Graph / Twitter tags, favicon."""
    opts = _extract_opts(url, wait_until, timeout, delay, block_ads)
    return await _run_extract(extract.get_metadata, opts)


@router.get("/v1/links")
async def links_route(
    request: Request,
    url: str = Query(...),
    scope: str = "all",
    wait_until: str = "networkidle",
    timeout: int = config.DEFAULT_TIMEOUT_MS,
    delay: int = 0,
    block_ads: bool = False,
    _auth: str = Depends(require_auth),
):
    """Every link on the page. scope = all | internal | external."""
    opts = _extract_opts(url, wait_until, timeout, delay, block_ads)
    return await _run_extract(extract.get_links, opts, scope=scope)


@router.get("/v1/markdown")
async def markdown_route(
    request: Request,
    url: str = Query(...),
    main_only: bool = True,
    images: bool = True,
    format: str = "json",
    wait_until: str = "networkidle",
    timeout: int = config.DEFAULT_TIMEOUT_MS,
    delay: int = 0,
    block_ads: bool = False,
    _auth: str = Depends(require_auth),
):
    """The page as clean Markdown. format=json (default) or text."""
    if format not in ("json", "text"):
        return errors.bad_request("format must be json|text", {"param": "format"})
    opts = _extract_opts(url, wait_until, timeout, delay, block_ads)
    result = await _run_extract(extract.get_markdown, opts,
                                main_only=main_only, images=images)
    if format == "text" and result.status_code == 200:
        body = json.loads(result.body)
        return Response(content=body["markdown"], media_type="text/markdown; charset=utf-8")
    return result


@router.post("/v1/diff")
async def diff_route(req: DiffRequest, request: Request, _auth: str = Depends(require_auth)):
    """Compare two pages, or a page against an earlier capture.

    Returns how much changed, the changed regions, and share links to the
    before, after and marked-up diff images."""
    if not browser_mod.is_ready():
        return errors.unavailable()
    try:
        result = await diff.run(req.before, req.after, req.capture_opts(),
                                req.threshold, request)
    except ValueError as e:
        return errors.bad_request(str(e), {"param": "before/after/options", "reason": str(e)})
    except PlaywrightTimeout:
        return errors.timeout()
    except Exception as e:
        logger.exception("diff failed")
        detail = {"error": str(e)} if config.DEBUG else None
        return errors.server_error(details=detail)
    return JSONResponse(result)


@router.delete("/v1/captures/{capture}")
async def delete_capture(capture: str, request: Request, _auth: str = Depends(require_auth)):
    """Take down a share link now instead of waiting for it to expire.

    `capture` is a capture_id or the share link's last part (`<id>.jpg`).
    Only the API key that created the link can delete it."""
    try:
        deleted = await captures.delete(capture, captures.owner_of(request))
    except captures.NotOwner:
        return errors.forbidden("This share link was created with a different API key.")
    if not deleted:
        return errors.not_found("Capture not found or already expired.")
    return Response(status_code=204)


# --- Monitoring --------------------------------------------------------------

@router.post("/v1/monitors", status_code=201)
async def create_monitor(req: MonitorRequest, request: Request, _auth: str = Depends(require_auth)):
    """Watch a page: screenshot it every interval_minutes, diff against the
    last capture, and call webhook_url when more than threshold_percent
    changed. The first check (the baseline) runs within a minute."""
    interval = int(req.interval_minutes * 60)
    if interval < config.MONITOR_MIN_INTERVAL_SECONDS:
        return errors.bad_request(
            f"interval_minutes must be at least {config.MONITOR_MIN_INTERVAL_SECONDS / 60:g}.",
            {"param": "interval_minutes"})
    try:
        opts = req.capture_opts()
        m = await monitors.create(
            owner=captures.owner_of(request), url=req.url, interval_seconds=interval,
            threshold_percent=req.threshold_percent, options=opts,
            webhook_url=req.webhook_url, webhook_secret=req.webhook_secret,
            base_url=captures.base_url(request))
    except monitors.LimitReached as e:
        return errors.error_response(409, str(e))
    return JSONResponse(monitors.public_view(m), status_code=201)


@router.get("/v1/monitors")
async def list_monitors(request: Request, _auth: str = Depends(require_auth)):
    """Monitors created with this API key, with their last result."""
    items = await monitors.list_owned(captures.owner_of(request))
    return JSONResponse({"count": len(items), "monitors": [monitors.public_view(m) for m in items]})


async def _owned_monitor(monitor_id: str, request: Request):
    try:
        m = await monitors.get_owned(monitor_id, captures.owner_of(request))
    except monitors.NotOwner:
        return None, errors.forbidden("This monitor was created with a different API key.")
    if m is None:
        return None, errors.not_found("Monitor not found.")
    return m, None


@router.get("/v1/monitors/{monitor_id}")
async def get_monitor(monitor_id: str, request: Request, _auth: str = Depends(require_auth)):
    m, err = await _owned_monitor(monitor_id, request)
    return err or JSONResponse(monitors.public_view(m))


@router.post("/v1/monitors/{monitor_id}/check")
async def check_monitor(monitor_id: str, request: Request, _auth: str = Depends(require_auth)):
    """Run a check now instead of waiting. Returns its result."""
    m, err = await _owned_monitor(monitor_id, request)
    if err:
        return err
    if not browser_mod.is_ready():
        return errors.unavailable()
    result = await monitors.check(m)
    return JSONResponse({"monitor": monitors.public_view(m), "result": result})


@router.delete("/v1/monitors/{monitor_id}")
async def delete_monitor(monitor_id: str, request: Request, _auth: str = Depends(require_auth)):
    m, err = await _owned_monitor(monitor_id, request)
    if err:
        return err
    await monitors.delete(monitor_id, captures.owner_of(request))
    return Response(status_code=204)


@router.get("/v1/devices")
async def devices_route(request: Request, _auth: str = Depends(require_auth)):
    return JSONResponse({"devices": screenshot.list_devices(),
                         "count": len(screenshot.list_devices())})


# Shareable links — no auth. The id is the secret: 128 random bits.
@router.get("/c/{name}", include_in_schema=False)
async def shared_capture(name: str):
    cap = await captures.get(name)
    if cap is None:
        return errors.not_found("Capture not found or expired.")
    return Response(content=cap.data, media_type=cap.media_type, headers={
        "Cache-Control": f"public, max-age={max(0, int(cap.expires_at - time.time()))}",
        "X-Robots-Tag": "noindex",
    })


# Health checks — no auth.
@router.get("/healthz")
async def healthz():
    return JSONResponse({"status": "ok", "browser": browser_mod.is_ready(),
                         "job_store": jobs.store_name(),
                         "capture_store": captures.store_name(),
                         "monitors": await monitors.count(), "monitor_store": monitors.store_name()})


_UI = Path(__file__).parent / "static" / "index.html"


@router.get("/", include_in_schema=False)
async def root(request: Request):
    # Browsers get the web interface; API clients get a JSON index.
    if "text/html" in request.headers.get("accept", ""):
        return FileResponse(_UI, media_type="text/html")
    return JSONResponse({
        "name": "urltoscreenshot",
        "docs": "/docs",
        "ui": "/ (open in a browser)",
        "mcp": "/mcp",
        "endpoints": [
            "GET /v1/screenshots/image",
            "GET /v1/screenshots/json",
            "GET /v1/pdf",
            "POST /v1/batch",
            "POST /v1/async/screenshots/image",
            "GET /v1/jobs/{job_id}",
            "GET /v1/devices",
            "GET /v1/metadata",
            "GET /v1/links",
            "GET /v1/markdown",
            "POST /v1/diff",
            "DELETE /v1/captures/{capture_id}",
            "POST /v1/monitors",
            "GET /v1/monitors",
            "GET /v1/monitors/{monitor_id}",
            "POST /v1/monitors/{monitor_id}/check",
            "DELETE /v1/monitors/{monitor_id}",
            "GET /c/{capture_id} (public share links)",
        ],
    })

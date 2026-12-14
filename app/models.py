"""Request models + param normalization for the screenshot endpoints."""
from typing import Any, Optional

from pydantic import BaseModel, Field, field_validator


class ScreenshotOptions(BaseModel):
    url: str
    width: Optional[int] = None
    height: Optional[int] = None
    type: Optional[str] = None  # jpeg | png
    quality: int = 80
    full_page: bool = False
    dark_mode: bool = False
    emulate_device: Optional[str] = None
    mobile: bool = False
    scale: Optional[float] = None
    delay: int = 0
    wait_until: str = "networkidle"
    timeout: int = 10000
    selector: Optional[str] = Field(None, max_length=500)  # capture one element
    block_ads: bool = False      # abort ad/tracker requests, hide ad slots
    hide_banners: bool = False   # remove cookie/consent banners

    @field_validator("type")
    @classmethod
    def _type(cls, v):
        if v is not None and v.lower() not in ("jpeg", "png"):
            raise ValueError("type must be 'jpeg' or 'png'")
        return v

    @field_validator("quality")
    @classmethod
    def _quality(cls, v):
        if not 1 <= v <= 100:
            raise ValueError("quality must be 1-100")
        return v

    @field_validator("wait_until")
    @classmethod
    def _wait(cls, v):
        if v not in ("load", "networkidle", "domcontentloaded"):
            raise ValueError("wait_until must be load|networkidle|domcontentloaded")
        return v

    @field_validator("url")
    @classmethod
    def _url(cls, v):
        if not (v.startswith("http://") or v.startswith("https://")):
            raise ValueError("url must be a valid http(s) URL")
        return v

    def to_opts(self) -> dict[str, Any]:
        # Flatten to a plain dict, dropping unset optionals.
        out: dict[str, Any] = {"url": self.url}
        for k in ("width", "height", "type", "quality", "full_page",
                  "dark_mode", "emulate_device", "mobile", "scale",
                  "delay", "wait_until", "timeout", "selector",
                  "block_ads", "hide_banners"):
            val = getattr(self, k)
            if val is not None:
                out[k] = val
        return out


class BatchRequest(BaseModel):
    requests: list[ScreenshotOptions] = Field(..., min_length=1)

    @field_validator("requests")
    @classmethod
    def _len(cls, v):
        if len(v) > 10:
            raise ValueError("at most 10 requests per batch")
        return v


class AsyncRequest(BaseModel):
    url: str
    options: dict[str, Any] = Field(default_factory=dict)
    webhook_url: Optional[str] = None
    webhook_secret: Optional[str] = None

    @field_validator("url")
    @classmethod
    def _url(cls, v):
        if not (v.startswith("http://") or v.startswith("https://")):
            raise ValueError("url must be a valid http(s) URL")
        return v


class DiffRequest(BaseModel):
    before: str = Field(..., description="URL to capture now, or a capture_id / share link from earlier")
    after: str = Field(..., description="URL to capture now, or a capture_id / share link from earlier")
    options: dict[str, Any] = Field(default_factory=dict,
                                    description="Screenshot options applied to both URLs (width, full_page, hide_banners…)")
    threshold: int = Field(40, ge=0, le=255,
                           description="Per-channel difference (0-255) a pixel needs to count as changed")

    def capture_opts(self) -> dict[str, Any]:
        opts = ScreenshotOptions(url="https://placeholder.invalid", **self.options).to_opts()
        opts.pop("url")
        opts.pop("type", None)
        return opts


class MonitorRequest(BaseModel):
    url: str
    interval_minutes: float = Field(60, gt=0, le=7 * 24 * 60,
                                    description="How often to check (minimum MONITOR_MIN_INTERVAL, 5 min by default)")
    threshold_percent: float = Field(0, ge=0, le=100,
                                     description="Percent of pixels that must change to count. 0 (default) = any "
                                                 "real change; rendering noise is already filtered out. A changed "
                                                 "price is often under 0.1%, so raise this only for busy pages.")
    options: dict[str, Any] = Field(default_factory=dict,
                                    description="Screenshot options (width, full_page, hide_banners, device…)")
    webhook_url: Optional[str] = Field(None, description="Called with event monitor.changed or monitor.failing")
    webhook_secret: Optional[str] = Field(None, description="Signs webhooks: HMAC-SHA256 in X-Webhook-Signature")

    @field_validator("url")
    @classmethod
    def _url(cls, v):
        if not (v.startswith("http://") or v.startswith("https://")):
            raise ValueError("url must be a valid http(s) URL")
        return v

    @field_validator("webhook_url")
    @classmethod
    def _hook(cls, v):
        if v and not (v.startswith("http://") or v.startswith("https://")):
            raise ValueError("webhook_url must be a valid http(s) URL")
        return v

    def capture_opts(self) -> dict[str, Any]:
        opts = ScreenshotOptions(url=self.url, **self.options).to_opts()
        opts.pop("url")
        opts.pop("type", None)
        return opts

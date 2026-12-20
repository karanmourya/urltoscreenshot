"""Visual diff of two captures: how much changed, where, and a marked-up image."""
import io
import math
from collections import deque
from dataclasses import dataclass

from PIL import Image, ImageChops, ImageDraw, ImageFilter

# Cells of GRID x GRID px are the unit for finding changed regions.
GRID = 16
# Never diff more than this many pixels per image (1280 x 10000): a
# full-page capture can be huge and a 512 MB instance holds several copies.
MAX_PIXELS = 1280 * 10_000
MAX_REGIONS = 50
# A cell only counts as changed when at least this many of its pixels changed.
# Real edits are dense; JPEG ringing and anti-aliasing leave a sparse few.
MIN_CELL_PIXELS = 16


@dataclass
class DiffResult:
    changed_pixels: int
    total_pixels: int
    width: int
    height: int
    before_size: tuple[int, int]
    after_size: tuple[int, int]
    truncated: bool
    regions: list[dict]
    image: bytes  # JPEG: the after image, faded, with changes in red and boxed

    @property
    def changed_percent(self) -> float:
        return round(100 * self.changed_pixels / self.total_pixels, 3) if self.total_pixels else 0.0


def _load(data: bytes) -> Image.Image:
    img = Image.open(io.BytesIO(data))
    img.load()
    return img.convert("RGB")


def _fit(img: Image.Image, width: int, height: int) -> Image.Image:
    """Pad with white to width x height (crop if larger)."""
    if img.size == (width, height):
        return img
    canvas = Image.new("RGB", (width, height), "white")
    canvas.paste(img.crop((0, 0, min(img.width, width), min(img.height, height))), (0, 0))
    return canvas


def _cells(mask: Image.Image) -> Image.Image:
    """One pixel per GRID x GRID cell: 255 if the cell has enough changed
    pixels to count, else 0."""
    gw, gh = math.ceil(mask.width / GRID), math.ceil(mask.height / GRID)
    # Pad to whole cells so every cell averages over GRID*GRID pixels.
    padded = Image.new("L", (gw * GRID, gh * GRID), 0)
    padded.paste(mask, (0, 0))
    mean = padded.reduce(GRID)
    floor = 255 * MIN_CELL_PIXELS / (GRID * GRID)
    return mean.point(lambda v: 255 if v >= floor else 0)


def _regions(cells: Image.Image, width: int, height: int) -> list[dict]:
    """Box groups of changed cells; cells up to two apart join one group."""
    gw, gh = cells.size
    px = cells.load()
    on = {(x, y) for y in range(gh) for x in range(gw) if px[x, y]}
    seen: set = set()
    boxes = []
    for start in on:
        if start in seen:
            continue
        seen.add(start)
        queue = deque([start])
        x0 = x1 = start[0]
        y0 = y1 = start[1]
        while queue:
            cx, cy = queue.popleft()
            x0, x1, y0, y1 = min(x0, cx), max(x1, cx), min(y0, cy), max(y1, cy)
            for dx in (-2, -1, 0, 1, 2):
                for dy in (-2, -1, 0, 1, 2):
                    n = (cx + dx, cy + dy)
                    if n in on and n not in seen:
                        seen.add(n)
                        queue.append(n)
        x, y = x0 * GRID, y0 * GRID
        w = min((x1 + 1) * GRID, width) - x
        h = min((y1 + 1) * GRID, height) - y
        boxes.append({"x": x, "y": y, "width": w, "height": h})
    boxes.sort(key=lambda b: b["width"] * b["height"], reverse=True)
    return boxes[:MAX_REGIONS]


def compare(before: bytes, after: bytes, threshold: int = 40) -> DiffResult:
    """Compare two images. Both are softened by a 1 px blur first, then a
    pixel counts as changed when any colour channel differs by more than
    threshold (0-255), and only in cells with MIN_CELL_PIXELS such pixels.
    Together these ignore JPEG and anti-aliasing noise but keep a one-word
    edit."""
    a, b = _load(before), _load(after)
    width, height = max(a.width, b.width), max(a.height, b.height)
    truncated = False
    if width * height > MAX_PIXELS:
        height = max(1, MAX_PIXELS // width)
        truncated = True
    a_fit, b_fit = _fit(a, width, height), _fit(b, width, height)

    delta = ImageChops.difference(a_fit.filter(ImageFilter.BoxBlur(1)),
                                  b_fit.filter(ImageFilter.BoxBlur(1)))
    r, g, bl = delta.split()
    strongest = ImageChops.lighter(ImageChops.lighter(r, g), bl)
    raw = strongest.point(lambda v: 255 if v > threshold else 0, mode="L")
    cells = _cells(raw)
    # Keep only changed pixels inside cells that count.
    keep = cells.resize((cells.width * GRID, cells.height * GRID), Image.NEAREST).crop((0, 0, width, height))
    mask = ImageChops.multiply(raw, keep)
    changed = mask.histogram()[255]
    regions = _regions(cells, width, height) if changed else []

    # Marked-up image: faded "after", changed pixels in red, regions boxed.
    faded = Image.blend(b_fit, Image.new("RGB", b_fit.size, "white"), 0.6)
    marked = Image.composite(Image.new("RGB", b_fit.size, (230, 30, 30)), faded, mask)
    draw = ImageDraw.Draw(marked)
    for box in regions:
        draw.rectangle([box["x"], box["y"], box["x"] + box["width"] - 1,
                        box["y"] + box["height"] - 1], outline=(230, 30, 30), width=3)
    out = io.BytesIO()
    marked.save(out, "JPEG", quality=85)

    return DiffResult(changed_pixels=changed, total_pixels=width * height,
                      width=width, height=height, before_size=a.size, after_size=b.size,
                      truncated=truncated, regions=regions, image=out.getvalue())


# --- Capturing both sides ----------------------------------------------------

async def _source(value: str, opts: dict, request) -> dict:
    """Resolve one side of a diff: a stored capture (id or share link from
    this server) or a live URL captured now as PNG."""
    from app import browser as browser_mod, captures, screenshot

    is_link = "/c/" in value
    if is_link or "://" not in value:
        cap = await captures.get(value)
        if cap is None:
            raise ValueError(f"capture not found or expired: {value}")
        if not cap.media_type.startswith("image/"):
            raise ValueError(f"capture is not an image: {value}")
        capture_id = captures.parse_id(value)
        return {"data": cap.data, "source": cap.url, "capture_id": capture_id,
                "share_url": captures.link(capture_id, cap.media_type, request),
                "captured": "stored"}

    shot_opts = {**opts, "url": value, "type": "png"}
    async with browser_mod.get_semaphore():
        seen: dict = {}
        data, media_type = await screenshot.capture(browser_mod.get_browser(), shot_opts, seen)
    info = await captures.share(data, media_type, value, request)
    return {"data": data, "source": value, "capture_id": info["capture_id"],
            "share_url": info["share_url"], "captured": "now", "blocked": seen.get("blocked")}


async def run(before: str, after: str, opts: dict, threshold: int = 40, request=None) -> dict:
    """Capture or load both sides, compare them, share the marked-up diff."""
    import asyncio

    from app import captures

    a, b = await asyncio.gather(_source(before, opts, request), _source(after, opts, request))
    result = await asyncio.to_thread(compare, a["data"], b["data"], threshold)
    diff_info = await captures.share(result.image, "image/jpeg", f"diff:{a['source']}", request)

    def side(s: dict, size: tuple[int, int]) -> dict:
        return {"source": s["source"], "captured": s["captured"], "width": size[0],
                "height": size[1], "capture_id": s["capture_id"], "share_url": s["share_url"],
                "blocked": s.get("blocked")}

    return {
        "changed": result.changed_pixels > 0,
        "changed_percent": result.changed_percent,
        "changed_pixels": result.changed_pixels,
        "total_pixels": result.total_pixels,
        "size_changed": result.before_size != result.after_size,
        "truncated": result.truncated,
        "threshold": threshold,
        "regions": result.regions,
        "before": side(a, result.before_size),
        "after": side(b, result.after_size),
        "diff": {"capture_id": diff_info["capture_id"], "share_url": diff_info["share_url"],
                 "expires_at": diff_info["expires_at"]},
    }

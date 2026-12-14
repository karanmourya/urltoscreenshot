<h1 align="center">Pixforge</h1>

<p align="center">
  Turn any URL into a screenshot or PDF with one HTTP call.<br>
  Self-hosted, a single Docker container, comfortable on 512&nbsp;MB of RAM.
</p>

<p align="center">
  <img alt="Python 3.11+" src="https://img.shields.io/badge/python-3.11%2B-3776AB?logo=python&logoColor=white">
  <img alt="FastAPI" src="https://img.shields.io/badge/FastAPI-0.115-009688?logo=fastapi&logoColor=white">
  <img alt="Playwright" src="https://img.shields.io/badge/Playwright-1.49-2EAD33?logo=playwright&logoColor=white">
  <img alt="Docker" src="https://img.shields.io/badge/docker-ready-2496ED?logo=docker&logoColor=white">
  <img alt="Render free tier" src="https://img.shields.io/badge/Render-free%20tier-46E3B7?logo=render&logoColor=white">
  <a href="LICENSE"><img alt="MIT license" src="https://img.shields.io/badge/license-MIT-blue"></a>
</p>

<p align="center">
  <a href="#quick-start">Quick start</a> ·
  <a href="#usage">Usage</a> ·
  <a href="#api-reference">API reference</a> ·
  <a href="#configuration">Configuration</a> ·
  <a href="docs/deployment.md">Deploying</a>
</p>

<p align="center">
  <img src="docs/assets/linear-desktop.jpg" alt="linear.app captured by Pixforge at 1440x900" width="820">
</p>

```bash
curl -H "Authorization: Bearer $PIXFORGE_API_KEY" \
  "http://localhost:10000/v1/screenshots/image?url=https://github.com&full_page=true" -o shot.jpg
```

Pixforge is a small FastAPI service wrapped around a headless Chromium. Use it
for link previews, Open Graph images, visual regression checks, archiving pages,
or giving an AI agent a pair of eyes. It covers what the paid screenshot APIs do
(full page, dark mode, device emulation, PDFs, batches, async jobs with signed
webhooks) and you can run it on a free Render instance.

## Features

- **Screenshots** as JPEG or PNG, at any viewport size, of the viewport or the whole page
- **PDFs** in any paper format, portrait or landscape
- **Dark mode** through `prefers-color-scheme: dark`
- **133 device presets** (iPhone, Pixel, iPad, Galaxy…) from Playwright's registry
- **Retina output** with `scale=2`
- **Batches** of up to 10 URLs in one request
- **Async jobs** you can poll, or get delivered to a webhook signed with HMAC-SHA256
- **Rate limiting per key**, with `X-RateLimit-*` headers and `429 Retry-After`
- **Uniform JSON errors**, with interactive Swagger docs at `/docs`
- **Built for low memory**: one shared browser, an isolated context per request, fonts and media blocked

## Examples

Every image here came straight out of Pixforge, unedited.

**Desktop** at `width=1440&height=900`:

<table>
  <tr>
    <td><img src="docs/assets/apple-desktop.jpg" alt="apple.com at 1440x900"></td>
    <td><img src="docs/assets/linear-desktop.jpg" alt="linear.app at 1440x900"></td>
  </tr>
  <tr>
    <td align="center"><sub><code>url=https://www.apple.com/in/</code></sub></td>
    <td align="center"><sub><code>url=https://linear.app</code></sub></td>
  </tr>
</table>

**Phone** with `emulate_device=iPhone 15 Pro`. One parameter sets the viewport,
pixel ratio, user agent and touch support:

<p align="center">
  <img src="docs/assets/apple-phone.jpg" alt="apple.com emulated on an iPhone 15 Pro" width="250">
  &nbsp;&nbsp;
  <img src="docs/assets/linear-phone.jpg" alt="linear.app emulated on an iPhone 15 Pro" width="250">
</p>

**Light vs dark** with `dark_mode=true`. Same URL, same viewport:

<table>
  <tr>
    <td><img src="docs/assets/github-light.jpg" alt="Light mode capture"></td>
    <td><img src="docs/assets/github-dark.jpg" alt="Dark mode capture"></td>
  </tr>
  <tr>
    <td align="center"><sub>default</sub></td>
    <td align="center"><sub><code>dark_mode=true</code></sub></td>
  </tr>
</table>

**Full page** with `full_page=true`. One request returns the whole scroll height.
This one is a long GitHub README at 1280&times;15027&nbsp;px:

<p align="center">
  <a href="docs/assets/example-full-page.jpg">
    <img src="docs/assets/example-full-page.jpg" alt="Full-page capture of a long GitHub README" width="260">
  </a>
  <br><sub>Click to open at full size.</sub>
</p>

## Quick start

### With Docker

```bash
git clone https://github.com/karanmourya/urltoscreenshot.git
cd urltoscreenshot
docker build -t pixforge .
docker run --rm -p 10000:10000 -e PIXFORGE_API_KEY=changeme pixforge
```

### Without Docker

You need Python 3.11 or 3.12 and [uv](https://docs.astral.sh/uv/).

```bash
uv venv --python 3.12
uv pip install -r requirements.txt
uv run playwright install chromium chromium-headless-shell

PIXFORGE_API_KEY=changeme uv run uvicorn app.main:app --port 10000
```

The browser takes a few seconds to boot. Wait until the health check says it's
ready:

```bash
curl http://localhost:10000/healthz
# {"status":"ok","browser":true}
```

Then open <http://localhost:10000/docs> to try every endpoint in your browser.

## Usage

Every `/v1` endpoint needs `Authorization: Bearer <PIXFORGE_API_KEY>`.

```bash
B=http://localhost:10000
K="Authorization: Bearer changeme"

# Screenshot to a file
curl -H "$K" "$B/v1/screenshots/image?url=https://example.com" -o shot.jpg

# Lossless PNG at 2x, the whole page
curl -H "$K" "$B/v1/screenshots/image?url=https://example.com&type=png&scale=2&full_page=true" -o shot.png

# Phone in dark mode
curl -H "$K" "$B/v1/screenshots/image?url=https://example.com&emulate_device=Pixel%207&dark_mode=true" -o phone.jpg

# PDF
curl -H "$K" "$B/v1/pdf?url=https://example.com&format=A4&landscape=true" -o page.pdf

# Several URLs at once (returns base64 images)
curl -H "$K" -H "Content-Type: application/json" -X POST "$B/v1/batch" \
  -d '{"requests":[{"url":"https://example.com"},{"url":"https://example.org","dark_mode":true}]}'
```

<details>
<summary><b>Python</b></summary>

```python
import os, requests

BASE = "http://localhost:10000"
HEADERS = {"Authorization": f"Bearer {os.environ['PIXFORGE_API_KEY']}"}

r = requests.get(f"{BASE}/v1/screenshots/image",
                 params={"url": "https://example.com", "full_page": "true"},
                 headers=HEADERS, timeout=60)
r.raise_for_status()
open("shot.jpg", "wb").write(r.content)
```
</details>

<details>
<summary><b>JavaScript (Node 18+)</b></summary>

```js
import { writeFile } from "node:fs/promises";

const url = new URL("http://localhost:10000/v1/screenshots/image");
url.searchParams.set("url", "https://example.com");
url.searchParams.set("dark_mode", "true");

const res = await fetch(url, {
  headers: { Authorization: `Bearer ${process.env.PIXFORGE_API_KEY}` },
});
if (!res.ok) throw new Error(await res.text());
await writeFile("shot.jpg", Buffer.from(await res.arrayBuffer()));
```
</details>

### Async jobs and webhooks

Long pages can take a while. Submit a job and get a `202` back straight away:

```bash
curl -H "$K" -H "Content-Type: application/json" -X POST "$B/v1/async/screenshots/image" \
  -d '{
        "url": "https://example.com",
        "options": { "full_page": true },
        "webhook_url": "https://your-app.com/hooks/pixforge",
        "webhook_secret": "s3cret"
      }'
# {"job_id":"…","access_token":"…","status":"pending","status_url":"/v1/jobs/…"}
```

You can poll `GET /v1/jobs/{job_id}` with `Authorization: Bearer <access_token>`.
Your admin key works there too. Polling without a token returns `401`.
Or you can wait: when the job finishes, Pixforge POSTs the result to
`webhook_url` and signs it in the `X-Pixforge-Signature` header. Check the
signature before you trust the body:

```js
import crypto from "node:crypto";

function isValid(rawBody, signature, secret) {
  const expected = crypto.createHmac("sha256", secret).update(rawBody).digest("hex");
  return crypto.timingSafeEqual(Buffer.from(expected), Buffer.from(signature));
}
```

Jobs live in memory and expire after 24 hours.

## API reference

| Method | Path | Returns |
|---|---|---|
| `GET` | `/v1/screenshots/image` | Image bytes (`image/jpeg` or `image/png`) |
| `GET` | `/v1/screenshots/json` | `{ image (base64), url, media_type, options }` |
| `GET` | `/v1/pdf` | `application/pdf` |
| `POST` | `/v1/batch` | `{ total, successful, failed, results[] }` |
| `POST` | `/v1/async/screenshots/image` | `202` with `job_id` and `access_token` |
| `GET` | `/v1/jobs/{job_id}` | Job status and result |
| `GET` | `/v1/devices` | Names you can pass to `emulate_device` |
| `GET` | `/healthz` | `{ status, browser }`, no auth needed |
| `GET` | `/docs` | Swagger UI, no auth needed |

### Screenshot options

These work on `/image` and `/json`, on each item of a `/batch`, and inside
`options` of an async job.

| Param | Default | Description |
|---|---|---|
| `url` | required | `http://` or `https://` only |
| `width`, `height` | `1280`, `720` | Viewport size in CSS pixels |
| `type` | `jpeg` | `jpeg` or `png` |
| `quality` | `80` | 1–100, JPEG only |
| `full_page` | `false` | Capture the whole scroll height |
| `dark_mode` | `false` | Emulate `prefers-color-scheme: dark` |
| `emulate_device` | – | A name from `/v1/devices`; overrides `width`/`height` |
| `mobile` | `false` | Mobile viewport with touch |
| `scale` | `1` | Device pixel ratio (`2` gives Retina output) |
| `delay` | `0` | Milliseconds to wait after load, for animations |
| `wait_until` | `networkidle` | `load`, `domcontentloaded` or `networkidle` |
| `timeout` | `10000` | Navigation timeout in milliseconds |

`/v1/pdf` takes `url`, `format` (default `A4`), `landscape`, `width`, `height`,
`dark_mode`, `emulate_device`, `wait_until` and `timeout`.

### Errors

Every error has the same shape:

```json
{ "error": true, "code": 400, "message": "Invalid request parameters.", "details": { } }
```

| Code | When |
|---|---|
| `400` | Bad parameter: wrong URL scheme, unknown device, quality out of range… |
| `401` | Missing or wrong key, or a job polled without its token |
| `403` | Wrong `access_token` for that job |
| `404` | Job not found or expired |
| `429` | Rate limit hit. Wait for `Retry-After` seconds. |
| `500` | Capture failed (a timeout or a page that crashes Chromium) |
| `503` | The browser is still booting. Retry in a few seconds. |

## Configuration

Everything is set through environment variables (see [`app/config.py`](app/config.py)).

| Variable | Default | Description |
|---|---|---|
| `PIXFORGE_API_KEY` | – | Bearer key for every `/v1` route. **Set this.** |
| `PIXFORGE_RATE_LIMIT` | `10` | Requests per minute, per key |
| `PIXFORGE_CONCURRENCY` | `1` | How many captures run at once |
| `PIXFORGE_WIDTH` / `PIXFORGE_HEIGHT` | `1280` / `720` | Default viewport |
| `PIXFORGE_TYPE` | `jpeg` | Default image format |
| `PIXFORGE_QUALITY` | `80` | Default JPEG quality |
| `PIXFORGE_TIMEOUT_MS` | `10000` | Default navigation timeout |
| `PIXFORGE_JOB_TTL` | `86400` | How long async jobs are kept, in seconds |
| `PIXFORGE_RAPIDAPI_PROXY_SECRET` | – | Only accept traffic from RapidAPI ([details](docs/deployment.md#selling-it-on-rapidapi)) |
| `PIXFORGE_DEBUG` | `false` | Include the real exception in `500` responses. Development only. |
| `PIXFORGE_NAME` | `Pixforge` | Product name. Also sets the webhook header (`X-<name>-Signature`). |

**How much concurrency?** Chromium uses about 200&nbsp;MB, and each open page
adds 30–60&nbsp;MB. Use `1` on 512&nbsp;MB, `3`–`4` on 2&nbsp;GB, and `5`–`8`
on 4&nbsp;GB or more. If the process gets OOM-killed, lower it.

## How it works

```
request ─▶ rate limiter ─▶ auth ─▶ FastAPI route
                                        │
                                        ▼
                   shared Chromium (launched once at startup)
                                        │  wait for a free slot (semaphore)
                                        ▼
               new isolated context ─▶ goto ─▶ screenshot / pdf ─▶ close context
```

- **One browser, many contexts.** Launching Chromium for every request costs
  2–5&nbsp;s. Pixforge launches it once and gives each request a fresh context,
  so no cookies or cache leak between requests.
- **A semaphore caps the work.** Only `PIXFORGE_CONCURRENCY` captures run at a
  time, so a burst of traffic waits in line instead of running out of memory.
- **Fonts and media are blocked.** It drops `<video>`, audio and webfont requests,
  so pages load noticeably faster. The trade-off: text renders in system fonts.
  Remove `font` from `BLOCKED_RESOURCE_TYPES` in `config.py` if you need exact
  typography.
- **No database.** Async jobs live in a dict that a background sweep cleans up.
  The trade-off: jobs are lost on restart.

```
app/
├── main.py        app factory, rate-limit middleware, startup/shutdown
├── routes.py      every endpoint plus auth
├── screenshot.py  capture logic and device presets
├── browser.py     shared Chromium and the concurrency semaphore
├── jobs.py        in-memory job store and webhook delivery
├── models.py      request validation
├── errors.py      the error envelope
└── config.py      environment settings
```

## Deploying

The repo includes a [`render.yaml`](render.yaml) blueprint for the Render free
tier, and the Dockerfile runs on any container host (Fly.io, Railway, Cloud Run,
a VPS). See **[docs/deployment.md](docs/deployment.md)** for:

- deploying to Render in one click and keeping a free instance awake
- putting it behind RapidAPI to sell access
- picking rate limits that match your plans

## Testing

Start a local instance, then run the feature suite against it:

```bash
bash test_features.sh       # 24 checks: formats, devices, batch, async, webhooks, errors, rate limit
```

[`TEST_REPORT.md`](TEST_REPORT.md) has the results of the last run.

## Roadmap

- [ ] `/v1/metadata`: title, Open Graph tags, favicon
- [ ] `/v1/markdown`: the page as clean Markdown
- [ ] `/v1/links`: every link on the page
- [ ] Element screenshots via a CSS selector
- [ ] Hide cookie banners and ads before capture
- [ ] Optional Redis job store, so jobs survive restarts

Ideas and PRs are welcome. Open an issue first if it's something big.

## Contributing

1. Fork the repo and create a branch.
2. Make your change and run `bash test_features.sh` against a local instance.
3. Open a pull request that says what changed and why.

Bug reports are most useful with the exact request (URL and parameters) and the
response you got.

## License

[MIT](LICENSE). Use it, fork it, sell it.

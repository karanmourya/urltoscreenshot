<h1 align="center">urltoscreenshot</h1>

<p align="center">
  Screenshots, PDFs, Markdown and visual diffs of any URL, from an API,<br>
  a web page, or any AI agent over MCP. Self-hosted, free on Render.
</p>

<p align="center">
  <a href="https://render.com/deploy?repo=https://github.com/karanmourya/urltoscreenshot">
    <img src="https://render.com/images/deploy-to-render-button.svg" alt="Deploy to Render">
  </a>
</p>

<p align="center">
  <img alt="Python 3.11+" src="https://img.shields.io/badge/python-3.11%2B-3776AB?logo=python&logoColor=white">
  <img alt="FastAPI" src="https://img.shields.io/badge/FastAPI-0.168-009688?logo=fastapi&logoColor=white">
  <img alt="Playwright" src="https://img.shields.io/badge/Playwright-1.49-2EAD33?logo=playwright&logoColor=white">
  <img alt="Docker" src="https://img.shields.io/badge/docker-ready-2496ED?logo=docker&logoColor=white">
  <img alt="Render free tier" src="https://img.shields.io/badge/Render-free%20tier-46E3B7?logo=render&logoColor=white">
  <a href="LICENSE"><img alt="MIT license" src="https://img.shields.io/badge/license-MIT-blue"></a>
  <a href="#for-ai-agents"><img alt="Agent-ready" src="https://img.shields.io/badge/agent-ready-8A2BE2"></a>
</p>

<p align="center">
  <a href="#web-interface">Web interface</a> ·
  <a href="#for-ai-agents">For AI agents</a> ·
  <a href="#mcp-server">MCP</a> ·
  <a href="#page-monitoring">Monitoring</a> ·
  <a href="#quick-start">Quick start</a> ·
  <a href="#authentication">Authentication</a> ·
  <a href="#usage">Usage</a> ·
  <a href="#api-reference">API reference</a> ·
  <a href="#configuration">Configuration</a> ·
  <a href="docs/deployment.md">Deploying</a>
</p>

<p align="center">
  <picture>
    <source media="(prefers-color-scheme: light)" srcset="docs/assets/ui-hero-light.jpg">
    <img src="docs/assets/ui-hero-dark.jpg" alt="The urltoscreenshot web interface with a page captured" width="820">
  </picture>
</p>

```bash
curl -H "X-API-Key: $API_KEY" \
  "http://localhost:10000/v1/screenshots/image?url=https://github.com&full_page=true" -o shot.jpg
```

urltoscreenshot is a small FastAPI service wrapped around a headless Chromium.
It does what the paid screenshot APIs do (full page, dark mode, 133 devices,
element shots, cookie-banner and ad removal, PDFs, batches, webhooks) on your
own server, behind your own API keys.

It also does what an agent's own browser can't:

- **Compare pages.** Preview vs production, or today vs yesterday: percent
  changed, the changed regions, and a marked-up image.
- **Watch pages for you.** Check a pricing page, a competitor or your own
  site on a schedule and get a webhook with a marked-up diff when it changes.
- **Share what it saw.** Every capture can get a public link, ready for a pull
  request, an issue or a chat.
- **Work for agents without a browser.** Chat apps, cloud agents and CI
  connect over [MCP](#mcp-server) and get screenshots, readable pages and diffs
  as tools.

People get a [web interface](#web-interface) for the same things, no code
needed.

> [!TIP]
> **Set it up with an AI agent.** Paste this into Claude Code, Codex, Cursor,
> Copilot or any coding agent:
>
> ```text
> Set up the urltoscreenshot API on this machine:
> https://github.com/karanmourya/urltoscreenshot
>
> Clone it, then follow the "Agent setup instructions" section of its README
> exactly. Start the server in the background, run the smoke test, and when it
> passes tell me the local URL, the docs URL and the API key from .env.
> ```
>
> The steps the agent follows are in [For AI agents](#for-ai-agents).
> Already running it? [Connect it as an MCP server](#mcp-server) and any agent
> can see and read the web through it, even one with no browser of its own.

## Features

**Capture**
- Screenshots as JPEG or PNG, of the viewport or the whole page, at any size, with `scale=2` for Retina
- PDFs in any paper format, portrait or landscape
- Dark mode, and 133 device presets (iPhone, Pixel, iPad, Galaxy…)
- One element only: pass a CSS `selector`
- Clean captures: `hide_banners` removes cookie pop-ups, `block_ads` blocks ad networks

**Read**
- `/v1/markdown`: the page as clean Markdown, for LLMs and RAG
- `/v1/metadata` (title, Open Graph, favicon) and `/v1/links`
- Rendered in a real browser, so JavaScript sites work

**Compare and share**
- Visual diff of two URLs, or of a page against an earlier capture
- Share links: `share=true` gives a public URL for any capture, and you can delete it any time

**Monitor**
- [Watch a page](#page-monitoring) on a schedule; a signed webhook tells you when it changes, with the diff
- From the API, the web interface's Monitor tab, or an agent ("watch this page")

**Use it from**
- A [web interface](#web-interface) at `/`
- The REST API, with interactive docs at `/docs`
- Any AI agent, through the [MCP server](#mcp-server) at `/mcp`

**Run it**
- One Docker container; fits Render's free tier (512&nbsp;MB)
- API keys, one per client, each with its own rate limit
- Batches of 10 URLs, async jobs with signed webhooks, optional Redis
- The same JSON error shape everywhere, with hints that say what to fix

## Examples

Every image here came straight out of urltoscreenshot, unedited. Click one to open it
full size.

### Desktop

`width=1440&height=900`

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

### Phone

`emulate_device=iPhone 15 Pro`: one parameter sets the viewport, pixel ratio,
user agent and touch support.

<p align="center">
  <img src="docs/assets/apple-phone.jpg" alt="apple.com emulated on an iPhone 15 Pro" width="250">
  &nbsp;&nbsp;
  <img src="docs/assets/linear-phone.jpg" alt="linear.app emulated on an iPhone 15 Pro" width="250">
</p>

### Before / after

**Cookie banner.** `hide_banners=true` blocks consent-manager scripts and hides
any banner that still shows up, including self-hosted ones like Stripe's.

<table>
  <tr>
    <th>Default</th>
    <th><code>hide_banners=true</code></th>
  </tr>
  <tr>
    <td><img src="docs/assets/stripe-banner.jpg" alt="stripe.com with its cookie banner in the bottom right"></td>
    <td><img src="docs/assets/stripe-clean.jpg" alt="stripe.com with the cookie banner removed"></td>
  </tr>
</table>

**Ads.** `block_ads=true` stops ad and tracker networks before they load. On
this news homepage it removes a full-screen takeover ad and the side skins. It
also makes captures faster: without it, the same page never went network-idle
and timed out at 30&nbsp;s. With it, the page loaded in under 4&nbsp;s.

<table>
  <tr>
    <th>Default</th>
    <th><code>block_ads=true</code></th>
  </tr>
  <tr>
    <td><img src="docs/assets/news-ads-on.jpg" alt="News homepage covered by a full-screen ad and side ad skins"></td>
    <td><img src="docs/assets/news-ads-off.jpg" alt="The same homepage with ads blocked"></td>
  </tr>
</table>

**Light / dark.** `dark_mode=true` emulates `prefers-color-scheme: dark`, so
sites with a dark theme render it.

<table>
  <tr>
    <th>Default</th>
    <th><code>dark_mode=true</code></th>
  </tr>
  <tr>
    <td><img src="docs/assets/github-light.jpg" alt="GitHub repository page in light mode"></td>
    <td><img src="docs/assets/github-dark.jpg" alt="GitHub repository page in dark mode"></td>
  </tr>
</table>

### One element

`selector=h1` crops the capture to the first visible match:

<p align="center">
  <img src="docs/assets/linear-h1.png" alt="Only the h1 headline of linear.app" width="640">
</p>

### Full page

`full_page=true` returns the whole scroll height in one request. An example
capture of a long GitHub README (1280&times;15027&nbsp;px) is too tall to show
here; open it from the repo at
[`docs/assets/example-full-page.jpg`](docs/assets/example-full-page.jpg).

## Web interface

Open your deployment in a browser (`https://<your-service>.onrender.com`, or
`http://127.0.0.1:10000` locally), paste an API key once, and use it without
writing any code.

<p align="center">
  <img src="docs/assets/ui-hero-light.jpg" alt="Web interface: screenshot tab with a page captured" width="820">
</p>

- **Screenshot**: full page, dark mode, any of the 133 devices, banners and ads
  removed. Download the image, copy a share link or capture ID, or delete the link.
- **Read as Markdown**: the page's main content, ready to copy or download as `.md`.
- **Compare**: two URLs, or a capture ID from earlier against a URL. Shows how
  much changed, the marked-up diff and both captures, plus a "Copy as
  Markdown" button that gives you a before/after/diff table for a pull request.
- **PDF**: preview and download, in A4, Letter, Legal or A3.
- **Monitor**: watch a page every 5 minutes to every day, with an optional
  webhook. Each watched page shows its last result, with links to the last
  diff, a **Check now** button and **Stop watching**.

<p align="center">
  <img src="docs/assets/ui-compare.png" alt="Web interface: compare tab showing 7.5% changed with changes marked in red" width="820">
</p>

<p align="center">
  <img src="docs/assets/ui-monitor.png" alt="Web interface: monitor tab watching news.ycombinator.com (6% changed at the last check) and example.com" width="820">
</p>

The page is plain HTML and JavaScript calling the same API, so it needs nothing
extra to deploy. The key stays in your browser (local storage); every request
still needs it. API clients that request `/` without asking for HTML still get
the JSON index. It follows your system's light or dark theme and works on a
phone.

## For AI agents

This repo is set up so a coding agent (Claude Code, Codex, Cursor, Copilot,
Gemini CLI, Aider…) can install and run it without help. Once it runs, agents
can also use it as an [MCP server](#mcp-server).

### Paste this into your coding agent

```text
Set up the urltoscreenshot API on this machine:
https://github.com/karanmourya/urltoscreenshot

Clone it, then follow the "Agent setup instructions" section of its README
exactly. Start the server in the background, run the smoke test, and when it
passes tell me the local URL, the docs URL and the API key from .env.
```

Once it's running, you can ask the agent things like:

```text
Using my urltoscreenshot server (URL and API key are in its .env), take a
full-page screenshot of https://example.com with cookie banners hidden and
save it as example.png.
```

```text
Using my urltoscreenshot server, get https://en.wikipedia.org/wiki/Screenshot
as Markdown and summarise it.
```

### Agent setup instructions

> **For the agent.** Run each step and check its result before going on. All
> commands are non-interactive and safe to re-run. Use a bash shell; on
> Windows use Git Bash or WSL.

**1. Prerequisites.** Check `git --version`, `uv --version` and `curl --version`.
If `uv` is missing, install it:
`curl -LsSf https://astral.sh/uv/install.sh | sh` (macOS/Linux) or
`powershell -ExecutionPolicy ByPass -c "irm https://astral.sh/uv/install.ps1 | iex"`
(Windows), then open a new shell. You don't need a system Python: uv fetches
Python 3.12.

**2. Clone and set up.**

```bash
git clone https://github.com/karanmourya/urltoscreenshot.git
cd urltoscreenshot
bash scripts/setup.sh
```

This creates `.venv` (Python 3.12), installs dependencies, downloads Chromium
(about 150&nbsp;MB, the slowest step) and writes `.env` with a random API key.
It ends with `Setup complete.`

**3. Start the server in the background.** It keeps running in the foreground,
so start it as a background process or in its own terminal:

```bash
bash scripts/start.sh            # http://127.0.0.1:10000, set PORT=... to change
```

**4. Verify.**

```bash
bash scripts/smoke.sh            # waits for Chromium, then checks auth, a screenshot and metadata
```

Success ends with `All good.` and exit code 0. If it fails, read the server's
output and see *Troubleshooting* below.

**5. Report back to the user:** the base URL (`http://127.0.0.1:10000`), the
interactive docs (`http://127.0.0.1:10000/docs`), the MCP endpoint
(`http://127.0.0.1:10000/mcp`), and the key, from `API_KEYS` in `.env`. If the
user wants you to use it as tools, add it as an MCP server (see
[MCP server](#mcp-server)) with the header `X-API-Key: <key>`.

**Using the API.** Every `/v1` call needs the header `X-API-Key: <key>`.

```bash
KEY=$(grep '^API_KEYS=' .env | cut -d= -f2 | cut -d, -f1)
B=http://127.0.0.1:10000

curl -H "X-API-Key: $KEY" "$B/v1/screenshots/image?url=https://example.com&full_page=true" -o shot.jpg
curl -H "X-API-Key: $KEY" "$B/v1/screenshots/image?url=https://example.com&hide_banners=true&block_ads=true" -o clean.jpg
curl -H "X-API-Key: $KEY" "$B/v1/screenshots/image?url=https://example.com&emulate_device=iPhone%2015%20Pro" -o phone.jpg
curl -H "X-API-Key: $KEY" "$B/v1/pdf?url=https://example.com" -o page.pdf
curl -H "X-API-Key: $KEY" "$B/v1/markdown?url=https://example.com&format=text"
curl -H "X-API-Key: $KEY" "$B/v1/metadata?url=https://example.com"
curl -H "X-API-Key: $KEY" "$B/v1/links?url=https://example.com"
```

All parameters are in the [API reference](#api-reference), and you can try them
at `/docs`. URL-encode parameter values: a space is `%20`.

**Troubleshooting**

| Symptom | Fix |
|---|---|
| `uv: command not found` right after installing it | Open a new shell, or add `~/.local/bin` (Windows: `%USERPROFILE%\.local\bin`) to `PATH`. |
| Chromium fails to launch on Linux: missing `libnss3`, `libatk`… | `sudo .venv/bin/playwright install-deps chromium`, or run the Docker image instead (see Quick start). |
| `NotImplementedError` at startup on Windows | Don't add `--reload` to uvicorn. Use `scripts/start.sh` as is. |
| Port 10000 already in use | `PORT=10001 bash scripts/start.sh`, then `PORT=10001 bash scripts/smoke.sh`. |
| `401` on every call | The header must be `X-API-Key: <key>` with a key from `API_KEYS` in `.env`. Restart the server after editing `.env`. |
| `503` | Chromium is still starting. Wait a few seconds and retry. |
| `500` with a timeout on one site | Slow or ad-heavy page. Add `block_ads=true`, or `wait_until=load&timeout=30000`. |

**Changing the code?** Run `API_KEYS=localkey,secondkey RATE_LIMIT=1000 bash scripts/start.sh`,
then `bash test_features.sh` against it (see [Testing](#testing)). Never commit
`.env`.

### MCP server

The same service is an [MCP](https://modelcontextprotocol.io) server at
`/mcp` (Streamable HTTP). Connect it and your agent gets a real browser as
tools, even if it has none of its own: chat apps, cloud agents, CI sandboxes.

| Tool | What it does |
|---|---|
| `screenshot_page` | Screenshot a page (full page, device, dark mode, one element). Returns the image and a share link. Cookie banners and ads are removed by default. |
| `read_page` | The page as clean Markdown, rendered by a real browser so JavaScript sites work |
| `page_metadata` | Title, description, Open Graph and Twitter tags, favicon |
| `page_links` | Every link, internal or external |
| `compare_pages` | Diff two pages, or a page against an earlier capture: percent changed, regions, a marked-up image and share links |
| `save_pdf` | The page as a PDF share link |
| `delete_share_link` | Take share links down before they expire ("delete that screenshot link") |
| `watch_page` | [Monitor](#page-monitoring) a page on a schedule and call a webhook when it changes |
| `list_monitors` | Watched pages, with their last result and diff links |
| `stop_monitor` | Stop watching a page |
| `list_devices` | Device names for the `device` option |

Every result that has an image also has a public share link, so the agent can
put what it saw into a pull request, an issue or a message.

Here it is in Claude Code: asked for a screenshot of linear.app, Claude
calls `screenshot_page`, sees the page and hands back a share link. Asked to
take the link down, it calls `delete_share_link`.

<p align="center">
  <img src="docs/assets/mcp-claude-code.png" alt="Claude Code using the urltoscreenshot MCP server to screenshot linear.app and return a share link" width="820">
</p>

Replace the URL with your deployment (`https://<your-service>.onrender.com/mcp`)
or a local one (`http://127.0.0.1:10000/mcp`), and the key with one from
`API_KEYS`.

**Claude Code**

```bash
claude mcp add --transport http urltoscreenshot https://<your-service>.onrender.com/mcp \
  --header "X-API-Key: <your key>"
```

**Cursor** (`~/.cursor/mcp.json`)

```json
{
  "mcpServers": {
    "urltoscreenshot": {
      "url": "https://<your-service>.onrender.com/mcp",
      "headers": { "X-API-Key": "<your key>" }
    }
  }
}
```

**VS Code** (`.vscode/mcp.json`)

```json
{
  "servers": {
    "urltoscreenshot": {
      "type": "http",
      "url": "https://<your-service>.onrender.com/mcp",
      "headers": { "X-API-Key": "<your key>" }
    }
  }
}
```

**Clients that only take a URL** (custom connectors in chat apps): put the key
in the URL, `https://<your-service>.onrender.com/mcp?key=<your key>`. This
works on `/mcp` only. A key in a URL can end up in logs and browser history,
so use a header wherever the client allows one, and give these clients their
own key so you can revoke it alone.

Notes:

- Only tool calls count against `RATE_LIMIT`; connecting and listing tools are
  free. Over the limit, the tool answers with how many seconds to wait.
- Errors explain themselves ("unknown device: Nokia 3310", "selector matched
  no visible element"), so the agent can fix its call.
- Images sent to the model are resized to 1024&nbsp;px wide and cropped at
  2048&nbsp;px tall to save tokens; the share link has the full capture.
- The server is stateless, so it survives a free instance going to sleep and
  works behind a load balancer.

## Quick start

### With Docker

You need [Docker](https://docs.docker.com/get-docker/) with Compose (Docker
Desktop includes it).

```bash
git clone https://github.com/karanmourya/urltoscreenshot.git
cd urltoscreenshot
cp .env.example .env        # then set API_KEYS in .env
docker compose up -d --build
curl http://localhost:10000/healthz
```

The server is on http://localhost:10000. Useful commands:

| Task | Command |
|---|---|
| See logs | `docker compose logs -f` |
| Stop | `docker compose down` |
| Update | `git pull && docker compose up -d --build` |
| Keep async jobs across restarts | set `REDIS_URL=redis://redis:6379/0` in `.env`, then `docker compose --profile redis up -d` |

Without Compose, plain Docker works too:

```bash
docker build -t urltoscreenshot .
docker run -d -p 10000:10000 --shm-size=1g --env-file .env urltoscreenshot
```

`.env` is never copied into the image, so your keys stay out of it.

### Without Docker

You need [uv](https://docs.astral.sh/uv/). The scripts do the rest:

```bash
bash scripts/setup.sh    # venv, deps, Chromium, .env with a new API key
bash scripts/start.sh    # serves on http://127.0.0.1:10000
bash scripts/smoke.sh    # in another terminal: checks it all works
```

Or by hand, with Python 3.11 or 3.12:

```bash
uv venv --python 3.12
uv pip install -r requirements.txt
uv run playwright install chromium chromium-headless-shell

API_KEYS=changeme uv run uvicorn app.main:app --port 10000
```

The browser takes a few seconds to boot. Wait until the health check says it's
ready:

```bash
curl http://localhost:10000/healthz
# {"status":"ok","browser":true,"job_store":"memory","capture_store":"memory"}
```

Then open <http://localhost:10000> for the [web interface](#web-interface), or
<http://localhost:10000/docs> to try every endpoint.

## Authentication

Every `/v1` endpoint needs an API key. You choose the keys: put them in
`API_KEYS`, separated by commas. Use one key per app or per person, so you can
revoke one without breaking the others.

```bash
# Make a strong key
python -c "import secrets; print(secrets.token_urlsafe(32))"

API_KEYS=key-for-my-blog,key-for-my-bot
```

Clients send a key in either header:

```bash
curl -H "Authorization: Bearer key-for-my-blog" "$B/v1/screenshots/image?url=https://example.com" -o shot.jpg
curl -H "X-API-Key: key-for-my-blog"           "$B/v1/screenshots/image?url=https://example.com" -o shot.jpg
```

- Each key has its own rate limit (`RATE_LIMIT` requests per minute).
- With no keys configured, every `/v1` call returns `401`. A forgotten setting
  never leaves your server open.
- `/healthz`, `/docs`, the web interface page and share links (`/c/…`) are
  public. The web page asks for a key before it does anything; `/mcp` needs one
  like `/v1`.
- On Render, the blueprint generates a random key on first deploy. Find it under
  **Environment** → `API_KEYS`.

**Try it in the browser.** Open `/docs`, click **Authorize**, paste a key, and
every endpoint becomes callable from the page:

<p align="center">
  <img src="docs/assets/auth-docs.png" alt="Interactive docs with the Authorize button" width="820">
</p>

<p align="center">
  <img src="docs/assets/auth-authorize.png" alt="Authorize dialog with an X-API-Key set" width="420">
</p>

<table>
  <tr>
    <th>No key: <code>401</code></th>
    <th>With <code>X-API-Key</code>: <code>200</code></th>
  </tr>
  <tr>
    <td><img src="docs/assets/auth-401.png" alt="Request without a key returns 401 with a hint"></td>
    <td><img src="docs/assets/auth-200.png" alt="Same request with X-API-Key returns 200"></td>
  </tr>
</table>

## Usage

All examples below send the key with `X-API-Key`. `Authorization: Bearer` works
the same way.

```bash
B=http://localhost:10000
K="X-API-Key: changeme"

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
HEADERS = {"X-API-Key": os.environ["API_KEY"]}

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
  headers: { "X-API-Key": process.env.API_KEY },
});
if (!res.ok) throw new Error(await res.text());
await writeFile("shot.jpg", Buffer.from(await res.arrayBuffer()));
```
</details>

### Page data: metadata, links, Markdown

The same browser that takes screenshots can read the page for you. JavaScript
runs first, so single-page apps work too.

```bash
# Title, description, canonical URL, Open Graph + Twitter tags, favicon
curl -H "$K" "$B/v1/metadata?url=https://github.com"

# Every link, absolute and de-duplicated; scope=internal|external to filter
curl -H "$K" "$B/v1/links?url=https://example.com&scope=external"

# The main content as Markdown (nav, footer and sidebars removed)
curl -H "$K" "$B/v1/markdown?url=https://en.wikipedia.org/wiki/Screenshot&format=text"
```

<details>
<summary>Sample <code>/v1/metadata</code> response</summary>

```json
{
  "url": "https://github.com/karanmourya/urltoscreenshot",
  "final_url": "https://github.com/karanmourya/urltoscreenshot",
  "status": 200,
  "title": "GitHub - karanmourya/urltoscreenshot: Self-hostable API that turns URLs into ...",
  "description": "Self-hostable API that turns URLs into screenshots, PDFs and Markdown. ...",
  "lang": "en",
  "theme_color": "#1e2327",
  "favicon": "https://github.githubassets.com/favicons/favicon.png",
  "icons": [{ "href": "https://github.githubassets.com/favicons/favicon.svg", "rel": "icon", "type": "image/svg+xml", "sizes": null }],
  "open_graph": {
    "image": "https://opengraph.githubassets.com/.../karanmourya/urltoscreenshot",
    "image:width": "1200",
    "image:height": "600",
    "site_name": "GitHub",
    "type": "object"
  },
  "twitter": { "card": "summary_large_image", "site": "@github" }
}
```
</details>

### Async jobs and webhooks

Long pages can take a while. Submit a job and get a `202` back straight away:

```bash
curl -H "$K" -H "Content-Type: application/json" -X POST "$B/v1/async/screenshots/image" \
  -d '{
        "url": "https://example.com",
        "options": { "full_page": true },
        "webhook_url": "https://your-app.com/hooks/screenshot",
        "webhook_secret": "s3cret"
      }'
# {"job_id":"…","access_token":"…","status":"pending","status_url":"/v1/jobs/…"}
```

You can poll `GET /v1/jobs/{job_id}` with `Authorization: Bearer <access_token>`.
The access token only works for that one job; it is not an API key.
Any API key works there too. Polling without a token returns `401`.
Or you can wait: when the job finishes, the result is POSTed to `webhook_url`
and signed in the `X-Webhook-Signature` header. Check the
signature before you trust the body:

```js
import crypto from "node:crypto";

function isValid(rawBody, signature, secret) {
  const expected = crypto.createHmac("sha256", secret).update(rawBody).digest("hex");
  return crypto.timingSafeEqual(Buffer.from(expected), Buffer.from(signature));
}
```

Jobs expire after 24 hours. They live in memory unless you set
`REDIS_URL`. With Redis, jobs survive restarts and any instance can
answer a poll.

### Blocked sites

Some sites answer automated browsers with a bot-protection page ("Just a
moment...", "Access is temporarily restricted", a CAPTCHA) instead of the real
one. urltoscreenshot spots these and tells you, so an agent doesn't mistake the
block page for the site. It does not try to get past them.

- `/v1/screenshots/image` adds an `X-Blocked` header with the reason.
- `/v1/screenshots/json` sets `"blocked"` to the reason (it is `null` otherwise).
- `/v1/diff` sets `blocked` on `before` and `after`.
- The MCP `screenshot_page` and `compare_pages` tools start their reply with a warning.
- A monitor counts a block page as a failed check, not a change.

### Share links

Add `share=true` to `/v1/screenshots/image`, `/v1/screenshots/json` or
`/v1/pdf` and the capture is also stored under a public link. Anyone with the
link can open it without a key, so you can drop it into a pull request, an
issue or a Slack message. `/v1/screenshots/json` puts the link in the body; the
image and PDF endpoints put it in the `X-Share-URL` header.

```bash
curl -H "$K" "$B/v1/screenshots/json?url=https://example.com&share=true"
# { "image": "…", "capture_id": "1LZ-zy09tT8R8GC3qDBFrA",
#   "share_url": "https://your-app.onrender.com/c/1LZ-zy09tT8R8GC3qDBFrA.jpg",
#   "expires_at": "2026-12-15T10:00:00Z", … }
```

- Links expire after 24 hours (`CAPTURE_TTL`), or take one down sooner:

  ```bash
  curl -X DELETE -H "$K" "$B/v1/captures/1LZ-zy09tT8R8GC3qDBFrA"   # 204, the link now gives 404
  ```

  Only the API key that created a link can delete it (`403` for any other).
  The web interface has a **Delete link** button, and agents have the
  `delete_share_link` MCP tool.
- The id is 128 random bits, so links can't be guessed or listed. Treat a link
  like the image itself: whoever has it can see it.
- Without Redis, captures are kept in memory, capped at 64&nbsp;MB
  (`CAPTURE_MEMORY_MB`) with the oldest dropped first. With `REDIS_URL` set,
  they go to Redis and survive restarts.
- Links use `PUBLIC_URL` as their host. On Render this is filled in for you.

### Visual diff

`POST /v1/diff` compares two pages and tells you what changed. Each side can be
a URL, captured now, or a `capture_id` or share link from earlier. So you can
check a preview deploy against production, or a page today against yesterday.

```bash
curl -H "$K" -H "Content-Type: application/json" -X POST "$B/v1/diff" -d '{
  "before": "https://example.com",
  "after":  "https://staging.example.com",
  "options": { "width": 1280, "full_page": true, "hide_banners": true }
}'
```

```json
{
  "changed": true,
  "changed_percent": 2.418,
  "size_changed": false,
  "regions": [ { "x": 496, "y": 288, "width": 48, "height": 32 } ],
  "before": { "source": "https://example.com", "captured": "now", "share_url": "…/c/….png" },
  "after":  { "source": "https://staging.example.com", "captured": "now", "share_url": "…/c/….png" },
  "diff":   { "share_url": "…/c/….jpg" }
}
```

The `diff` image is the "after" page, faded, with every changed pixel in red
and a box around each changed region. All three images come back as
[share links](#share-links), ready for a pull request.

To watch a page over time, save a capture with `share=true`, keep its
`capture_id`, and later diff it against the live URL:

```bash
curl -H "$K" -H "Content-Type: application/json" -X POST "$B/v1/diff" \
  -d '{"before": "1LZ-zy09tT8R8GC3qDBFrA", "after": "https://example.com/pricing"}'
```

- `options` takes the same fields as the screenshot endpoints and applies them
  to both URLs. Pages are captured as PNG, since JPEG artifacts would look like
  changes.
- `threshold` (0–255, default `40`) sets how different a pixel must be to
  count. The default ignores anti-aliasing and JPEG noise, even when comparing
  an old JPEG capture with a fresh PNG, but still catches a single changed
  word.
- Pages of different heights are padded with white and `size_changed` is
  `true`. Very tall pages are compared up to 1280&times;10000 pixels (or the same
  area at other widths) and `truncated` is `true`.
- Animated content (carousels, videos, timestamps) shows up as changes. Use
  `delay`, `hide_banners` or `block_ads` to make captures more stable.

### Page monitoring

Let the server watch a page for you. It screenshots the page on a schedule,
diffs it against the previous capture, and calls your webhook when it changes.

> [!IMPORTANT]
> **Monitoring needs a server that stays awake.** Checks run on a timer inside
> the app. Render's free plan puts the service to sleep after 15 minutes
> without traffic, and a sleeping server checks nothing. Either:
>
> - **Ping `/healthz` with a cron job** every 10 minutes, for example with
>   [cron-job.org](https://cron-job.org), UptimeRobot or a GitHub Actions
>   schedule. `/healthz` needs no key. Render's free plan gives 750 instance
>   hours a month, enough for one service running all month.
> - **Or use a paid plan** (Render Starter or above), which never sleeps.
>
> Also set `REDIS_URL`: without it, monitors live in memory and are lost
> whenever the service restarts or redeploys. Checks missed while the server
> was down run as soon as it is back.

```bash
curl -H "$K" -H "Content-Type: application/json" -X POST "$B/v1/monitors" -d '{
  "url": "https://example.com/pricing",
  "interval_minutes": 60,
  "webhook_url": "https://your-app.com/hooks/page-changed",
  "webhook_secret": "s3cret",
  "options": { "full_page": true, "hide_banners": true }
}'
# 201 {"monitor_id": "1NOj7_gD9LlX", "status": "waiting for first check", ...}
```

1. **Within a minute**, the first check captures the page. That capture is the
   baseline.
2. **Every `interval_minutes`** (5 minutes to 7 days), it captures the page
   again and runs the [visual diff](#visual-diff) against the baseline.
3. **When it changed**, your webhook gets a POST, and the new capture becomes
   the baseline for the next check:

```json
{
  "event": "monitor.changed",
  "monitor_id": "1NOj7_gD9LlX",
  "url": "https://example.com/pricing",
  "changed": true,
  "changed_percent": 0.036,
  "regions": [{ "x": 160, "y": 176, "width": 32, "height": 32 }],
  "before": "https://<your-service>.onrender.com/c/….png",
  "after": "https://<your-service>.onrender.com/c/….png",
  "diff": "https://<your-service>.onrender.com/c/….jpg",
  "checked_at": "2026-12-14T12:00:00Z",
  "previous_change_at": null
}
```

With a `webhook_secret`, every webhook carries `X-Webhook-Signature`, the
HMAC-SHA256 of the body, the same as [async jobs](#async-jobs-and-webhooks).
If the page fails to load three checks in a row, you get one
`monitor.failing` webhook with the error. No webhook? Read the results with
`GET /v1/monitors`.

| Method | Path | |
|---|---|---|
| `POST` | `/v1/monitors` | Start watching a page |
| `GET` | `/v1/monitors` | Your monitors, with each one's last result |
| `GET` | `/v1/monitors/{id}` | One monitor |
| `POST` | `/v1/monitors/{id}/check` | Check now instead of waiting |
| `DELETE` | `/v1/monitors/{id}` | Stop watching |

- `threshold_percent` (default `0`) ignores changes smaller than this share of
  the page. `0` already ignores rendering noise and still catches one changed
  digit in a price (0.036% of the page above), so raise it only for pages with
  small moving parts.
- `options` takes the screenshot fields (`width`, `full_page`, `selector`,
  `emulate_device`, `dark_mode`…). Use `selector` to watch just the part you
  care about, like `#pricing`, so a changing banner elsewhere doesn't count.
- Monitors belong to the API key that made them; other keys can't see, check
  or delete them. One key can have up to 20 (`MONITORS_PER_KEY`).
- Diff images are [share links](#share-links), so they expire after
  `CAPTURE_TTL`. The baseline is stored with the monitor and doesn't expire.
- Running several instances on one Redis? Each check runs on only one of them.

## API reference

| Method | Path | Returns |
|---|---|---|
| `GET` | `/v1/screenshots/image` | Image bytes (`image/jpeg` or `image/png`) |
| `GET` | `/v1/screenshots/json` | `{ image (base64), url, media_type, options }` |
| `GET` | `/v1/pdf` | `application/pdf` |
| `POST` | `/v1/batch` | `{ total, successful, failed, results[] }` |
| `POST` | `/v1/async/screenshots/image` | `202` with `job_id` and `access_token` |
| `GET` | `/v1/jobs/{job_id}` | Job status and result |
| `POST` | `/v1/diff` | `{ changed, changed_percent, regions[], before, after, diff }` with share links |
| `GET` | `/v1/devices` | Names you can pass to `emulate_device` |
| `GET` | `/v1/metadata` | Title, description, canonical, Open Graph, Twitter, icons, favicon |
| `GET` | `/v1/links` | `{ count, totals, links[] }` with `href`, `text`, `type`, `nofollow` |
| `GET` | `/v1/markdown` | `{ title, word_count, markdown }`, or `text/markdown` with `format=text` |
| `POST` | `/mcp` | MCP over Streamable HTTP (see [MCP server](#mcp-server)) |
| `GET` | `/c/{capture_id}` | A shared capture, no auth needed |
| `DELETE` | `/v1/captures/{capture_id}` | Take a share link down now. `204`, or `403` if another key made it |
| `POST` | `/v1/monitors` | Watch a page; see [Page monitoring](#page-monitoring) |
| `GET` | `/v1/monitors`, `/v1/monitors/{id}` | Your monitors and their last results |
| `POST` | `/v1/monitors/{id}/check` | Run a check now |
| `DELETE` | `/v1/monitors/{id}` | Stop watching |
| `GET` | `/` | The [web interface](#web-interface) in a browser; a JSON index otherwise |
| `GET` | `/healthz` | `{ status, browser, job_store, capture_store, monitors, monitor_store }`, no auth needed |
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
| `selector` | – | CSS selector; capture only the first visible match (`full_page` is ignored) |
| `hide_banners` | `false` | Remove cookie and consent banners before capture |
| `block_ads` | `false` | Block ad and tracker networks and hide ad slots. Also speeds up heavy pages. |
| `share` | `false` | Also store the capture and return a public link (`/image` and `/json` only, see [Share links](#share-links)) |

`/v1/pdf` takes `url`, `format` (default `A4`), `landscape`, `width`, `height`,
`dark_mode`, `emulate_device`, `wait_until`, `timeout`, `hide_banners`,
`block_ads` and `share`.

### Page data options

`/v1/metadata`, `/v1/links` and `/v1/markdown` all take `url`, `wait_until`,
`timeout`, `delay` and `block_ads`, plus:

| Endpoint | Param | Default | Description |
|---|---|---|---|
| `/v1/links` | `scope` | `all` | `all`, `internal` or `external` |
| `/v1/markdown` | `main_only` | `true` | Keep only the main article. `false` converts the whole page. |
| `/v1/markdown` | `images` | `true` | `false` drops images from the output |
| `/v1/markdown` | `format` | `json` | `text` returns raw `text/markdown` |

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
| `404` | Job or share link not found or expired |
| `429` | Rate limit hit. Wait for `Retry-After` seconds. |
| `500` | Capture failed (for example a page that crashes Chromium) |
| `504` | The page didn't finish loading in time. Raise `timeout`, or use `wait_until=load`. |
| `503` | The browser is still booting. Retry in a few seconds. |

## Configuration

Everything is set through environment variables (see [`app/config.py`](app/config.py)).

| Variable | Default | Description |
|---|---|---|
| `API_KEYS` | – | Comma-separated API keys. **Required**: with none, every `/v1` call gets `401`. |
| `RATE_LIMIT` | `10` | Requests per minute, per key |
| `CONCURRENCY` | `1` | How many captures run at once |
| `DEFAULT_WIDTH` / `DEFAULT_HEIGHT` | `1280` / `720` | Default viewport |
| `DEFAULT_TYPE` | `jpeg` | Default image format |
| `DEFAULT_QUALITY` | `80` | Default JPEG quality |
| `DEFAULT_TIMEOUT_MS` | `10000` | Default navigation timeout |
| `JOB_TTL` | `86400` | How long async jobs are kept, in seconds |
| `REDIS_URL` | – | e.g. `redis://localhost:6379/0`. Store async jobs, share links and monitors in Redis instead of memory. |
| `CAPTURE_TTL` | `86400` | How long share links work, in seconds |
| `CAPTURE_MEMORY_MB` | `64` | Memory cap for shared captures when Redis isn't set |
| `MONITOR_MIN_INTERVAL` | `300` | Shortest monitor interval, in seconds |
| `MONITOR_TICK` | `30` | How often the scheduler looks for due checks, in seconds |
| `MONITORS_PER_KEY` | `20` | Most monitors one API key may have |
| `PUBLIC_URL` | Render's URL | Host used in share links, e.g. `https://shots.example.com` |
| `DEBUG` | `false` | Include the real exception in `500` responses. Development only. |

> Upgrading from an older version? The old `PIXFORGE_*` names (`PIXFORGE_API_KEY`,
> `PIXFORGE_RATE_LIMIT`…) still work and log a warning at startup. Rename them
> whenever it suits you.

**How much concurrency?** Chromium uses about 200&nbsp;MB, and each open page
adds 30–60&nbsp;MB. Use `1` on 512&nbsp;MB, `3`–`4` on 2&nbsp;GB, and `5`–`8`
on 4&nbsp;GB or more. If the process gets OOM-killed, lower it.

## How it works

```mermaid
flowchart TD
    subgraph Clients
        A["REST API<br/>/v1/*"]
        B["MCP server<br/>/mcp"]
        C["Web interface<br/>/"]
    end

    A & B & C --> D["API key check<br/>+ per-key rate limit"]
    D --> E["Route or MCP tool"]
    E --> F{"Free slot?<br/>(CONCURRENCY semaphore)"}
    F -- "wait" --> F
    F -- "yes" --> G

    subgraph Browser["Shared Chromium (launched once at startup)"]
        G["New isolated context"] --> H["Open the page<br/>hide banners · block ads"]
        H --> I["Screenshot · PDF · Markdown · metadata"]
        I --> J["Close context"]
    end

    J --> K["Response"]
    J -. "share=true" .-> L[("Share links<br/>/c/id<br/>memory or Redis")]
    J -. "diff" .-> M["Visual diff<br/>% changed + regions"]

    subgraph Monitoring
        N["Scheduler<br/>every MONITOR_TICK s"] --> O["Due monitors"]
        O --> P["Capture"]
        P --> Q["Diff vs baseline"]
        Q -- "changed" --> R["Signed webhook<br/>monitor.changed"]
        Q -- "changed" --> S[("New baseline")]
    end

    P -.-> F
```

- **One browser, many contexts.** Launching Chromium for every request costs
  2–5&nbsp;s. The service launches it once and gives each request a fresh context,
  so no cookies or cache leak between requests.
- **A semaphore caps the work.** Only `CONCURRENCY` captures run at a
  time, so a burst of traffic waits in line instead of running out of memory.
- **Fonts and media are blocked.** It drops `<video>`, audio and webfont requests,
  so pages load noticeably faster. The trade-off: text renders in system fonts.
  Remove `font` from `BLOCKED_RESOURCE_TYPES` in `config.py` if you need exact
  typography.
- **Monitoring is a loop inside the app**, not an outside cron, so it needs
  nothing extra to deploy, but it only runs while the process is awake (see
  [Page monitoring](#page-monitoring)).
- **No database required.** By default async jobs live in memory and are lost on
  restart. Point `REDIS_URL` at a Redis instance and they persist with
  the same TTL. If Redis is unreachable at boot, the service logs it and falls back
  to memory instead of refusing to start.

```
app/
├── main.py        app factory, rate limiter, lifespan, mounts /mcp
├── auth.py        API keys
├── routes.py      REST endpoints and the / page
├── screenshot.py  open_page(), capture logic and device presets
├── extract.py     metadata, links and markdown extraction
├── cleanup.py     cookie-banner and ad removal
├── browser.py     shared Chromium and the concurrency semaphore
├── jobs.py        job store (memory or Redis) and webhook delivery
├── captures.py    share links (memory or Redis)
├── diff.py        visual diff
├── monitors.py    page monitoring: store, scheduler, webhooks
├── mcp_server.py  MCP tools
├── static/        the web interface (one HTML file)
├── models.py      request validation
├── errors.py      the error envelope
└── config.py      environment settings
```

## Deploying

Click the button, or in the Render dashboard go to **New → Blueprint** and pick
your fork. [`render.yaml`](render.yaml) creates a free Docker web service with a
generated API key.

<a href="https://render.com/deploy?repo=https://github.com/karanmourya/urltoscreenshot">
  <img src="https://render.com/images/deploy-to-render-button.svg" alt="Deploy to Render">
</a>

The Dockerfile runs on any container host (Fly.io, Railway, Cloud Run, a VPS).
See **[docs/deployment.md](docs/deployment.md)** for:

- Render setup and keeping a free instance awake (required for
  [page monitoring](#page-monitoring): a cron ping on `/healthz`, or a paid plan)
- managing API keys (adding, rotating, revoking)
- persisting async jobs with Redis
- a production checklist

## Testing

Start a local instance with two test keys, then run the feature suite against
it:

```bash
API_KEYS=localkey,secondkey RATE_LIMIT=1000 uv run uvicorn app.main:app --port 10000

bash test_features.sh       # 65 checks: auth, formats, devices, batch, async, selectors,
                            # cleanup, metadata, links, markdown, timeouts, share links,
                            # diff, monitors, MCP, errors, rate limit
```

The rate-limit check needs the default limit: run it against a server started
without `RATE_LIMIT=1000`.

```bash
bash scripts/smoke.sh       # quick check of a running server: health, auth, a capture, MCP
```

Set `B`, `API_KEY`, `API_KEY2` or `PY` to point it at something else.

[`TEST_REPORT.md`](TEST_REPORT.md) has the results of the last run.

## Roadmap

- [x] `/v1/metadata`: title, Open Graph tags, favicon
- [x] `/v1/markdown`: the page as clean Markdown
- [x] `/v1/links`: every link on the page
- [x] Element screenshots via a CSS selector
- [x] Hide cookie banners and ads before capture
- [x] Optional Redis job store, so jobs survive restarts
- [x] Share links for captures
- [x] Visual diff: two pages, or a page against an earlier capture
- [x] MCP server, so agents without a browser can use it
- [x] Web interface
- [x] Page monitoring: diff a page on a schedule and call a webhook when it changes
- [ ] `wait_for`: wait for a selector to appear before capturing
- [ ] `hide_selectors`: hide your own list of elements (chat widgets, popups)
- [ ] Run async jobs on a separate worker, so a crash mid-job isn't lost

Ideas and PRs are welcome. Open an issue first if it's something big.

## Contributing

1. Fork the repo and create a branch.
2. Make your change and run `bash test_features.sh` against a local instance.
3. Open a pull request that says what changed and why.

Bug reports are most useful with the exact request (URL and parameters) and the
response you got. For security problems, open a private security advisory on
GitHub instead of a public issue.

## License

[MIT](LICENSE). Use it, fork it, sell it.

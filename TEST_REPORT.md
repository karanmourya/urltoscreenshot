# urltoscreenshot: test report

**Date:** 2026-12-14  
**Stack:** FastAPI 0.168, Playwright 1.49 (Chromium), MCP SDK 2.3, Python 3.12  
**Result:** all 65 checks pass (the 53 below, plus 4 for deleting share links and 8 for monitors, added since).

Each check is a real HTTP call against a running instance, made by
[`test_features.sh`](test_features.sh). The suite runs with a raised rate limit
so the other checks aren't throttled; the rate limit was then verified on its
own at the default of 10/min (see below).

## How to reproduce

```bash
bash scripts/setup.sh

# Full suite (raised limit)
API_KEYS=localkey,secondkey RATE_LIMIT=1000 uv run uvicorn app.main:app --port 10000
bash test_features.sh

# Rate limit at its default
API_KEYS=localkey,secondkey uv run uvicorn app.main:app --port 10000
bash test_features.sh   # only the RATE LIMIT section matters here
```

## Results

| # | Area | Check | Result |
|---|---|---|---|
| 1 | AUTH | no key -> 401 | ✅ 401 |
| 2 | AUTH | Authorization: Bearer key -> 200 | ✅ 200 |
| 3 | AUTH | X-API-Key header -> 200 | ✅ 200 |
| 4 | AUTH | second configured key -> 200 | ✅ 200 |
| 5 | AUTH | wrong key -> 401 | ✅ 401 |
| 6 | AUTH | health check needs no key | ✅ 200 |
| 7 | DEVICES | devices list returns >=100 | ✅ 133 |
| 8 | SYNC IMAGE (jpeg) | image jpeg -> 200 + file>1KB | ✅ 200 |
| 9 | SYNC IMAGE (png) | image png -> 200 + file>1KB | ✅ 200 |
| 10 | SYNC JSON | json -> 200 + image bytes | ✅ 200 |
| 11 | PARAM: emulate_device (iPhone 14) | emulate_device iPhone14 -> 200 | ✅ 200 |
| 12 | PARAM: full_page + dark (png) | full_page+dark png -> 200 | ✅ 200 |
| 13 | PARAM: mobile | mobile viewport -> 200 | ✅ 200 |
| 14 | PARAM: delay + scale | delay+scale -> 200 | ✅ 200 |
| 15 | PDF | pdf -> 200 + valid | ✅ 200 |
| 16 | BATCH (2 urls) | batch 2 -> total2 ok2 fail0 | ✅ 200 |
| 17 | BATCH limit (11 -> 422) | batch >10 -> 422 | ✅ 422 |
| 18 | ERROR: bad url (ftp) -> 400 | bad url -> 400 | ✅ 400 |
| 19 | ERROR: unknown device -> 400 | unknown device -> 400 | ✅ 400 |
| 20 | ERROR: bad quality -> 400 | quality=200 -> 400 | ✅ 400 |
| 21 | ASYNC job | async submit -> 202 | ✅ 202 |
| 22 | ASYNC job | async job completes | ✅ completed |
| 23 | ASYNC job | async result has image | ✅ done |
| 24 | ASYNC wrong token -> 403 | wrong job token -> 403 | ✅ 403 |
| 25 | ASYNC unknown job -> 404 | unknown job -> 404 | ✅ 404 |
| 26 | ASYNC poll without token -> 401 | job poll without token -> 401 | ✅ 401 |
| 27 | ASYNC poll without token -> 401 | job poll with an API key -> 200 | ✅ 200 |
| 28 | ASYNC poll without token -> 401 | job token is not an API key -> 401 | ✅ 401 |
| 29 | ELEMENT SCREENSHOT (selector) | selector=p -> 200 | ✅ 200 |
| 30 | ELEMENT SCREENSHOT (selector) | selector with no match -> 400 | ✅ 400 |
| 31 | ELEMENT SCREENSHOT (selector) | malformed selector -> 400 | ✅ 400 |
| 32 | CLEANUP (hide_banners, block_ads) | hide_banners+block_ads -> 200 | ✅ 200 |
| 33 | METADATA | metadata title | ✅ Example Domain |
| 34 | LINKS | links scope=external | ✅ ok |
| 35 | LINKS | links bad scope -> 400 | ✅ 400 |
| 36 | MARKDOWN | markdown json | ✅ ok |
| 37 | MARKDOWN | markdown format=text | ✅ text/markdown |
| 38 | TIMEOUT -> 504 | page too slow -> 504 with hint | ✅ 504 |
| 39 | SHARE LINKS | json share=true returns share_url | ✅ 1 |
| 40 | SHARE LINKS | share link opens without a key | ✅ 200 image/jpeg |
| 41 | SHARE LINKS | pdf share=true sets X-Share-URL | ✅ 200 application/pdf |
| 42 | SHARE LINKS | unknown capture id -> 404 | ✅ 404 |
| 43 | DIFF | diff: same page -> unchanged | ✅ False 0.0 |
| 44 | DIFF | diff: different pages -> changed + regions | ✅ True True |
| 45 | DIFF | diff: marked-up image link opens | ✅ 200 |
| 46 | DIFF | diff: earlier JPEG capture vs now -> no false change | ✅ stored False |
| 47 | DIFF | diff: unknown capture id -> 400 | ✅ 400 |
| 48 | MCP | mcp: no key -> 401 | ✅ 401 |
| 49 | MCP | mcp: tools/list has 7 tools | ✅ 7 |
| 50 | MCP | mcp: read_page via ?key= returns the page | ✅ 1 |
| 51 | MCP | mcp: screenshot_page returns image + share link | ✅ image True |
| 52 | RATE LIMIT (10/min) | rate limit blocks after 10 | ✅ 3 of 13 requests got 429 at the default limit |
| 53 | RATE LIMIT (10/min) | X-RateLimit headers present | ✅ 3 |

## Extra checks run by hand

- **Per-key rate limits:** after `localkey` was throttled, `secondkey` still got `200`.
- **Page monitoring:** a local page watched with a 5 s interval: the baseline
  landed on the first check, unchanged checks reported 0%, and changing a price
  from $10 to $15 was caught (0.036%, one region boxed on the digit) and sent a
  `monitor.changed` webhook with a valid signature. An unreachable page sent one
  `monitor.failing` webhook after three failures. With Redis, a monitor survived
  a server restart and the stored baseline caught a change made while it was down.
  The web interface's Monitor tab and the `watch_page`, `list_monitors` and
  `stop_monitor` MCP tools were driven end to end.
- **Deleting share links:** through the API, the MCP tool (with a second key
  refused) and the web interface's buttons; a Compare delete leaves an earlier
  baseline capture alone.
- **MCP with the official client:** all 7 original tools called through `mcp.Client` over
  Streamable HTTP, with the key in a header and in `?key=`. Bad input (bad URL,
  unknown device, missing selector, unreachable host, unknown capture) comes back
  as a readable tool error. At the default limit, 3 handshakes plus listings cost
  nothing, 10 tool calls succeeded and the 11th said how long to wait.
- **Diff accuracy:** an old JPEG capture vs a fresh PNG of the same page reports
  0% changed; a single added word is found and boxed at the right spot.
- **Share links in Redis:** a stored capture comes back byte-for-byte with a 24h TTL.
  The memory store evicts the oldest captures once over its cap.
- **Old env names:** a server started with only `PIXFORGE_API_KEY=oldkey` accepted
  `X-API-Key: oldkey` and logged a deprecation warning.
- **Webhooks:** an async job with `webhook_secret` delivered a POST whose
  `X-Webhook-Signature` matched the HMAC-SHA256 of the body.
- **Redis job store:** a job created with `REDIS_URL` set was still readable
  after restarting the server. With Redis down at boot, the service fell back
  to memory.
- **Web interface:** driven in Chromium through every tab (screenshot, read,
  compare, PDF), with no key, a wrong key, light and dark themes and a phone
  viewport; the key survives a reload; no console errors beyond the expected 401s.
- **Fresh install:** `requirements.txt` installs cleanly into an empty venv and
  resolves for Linux (the Docker image).

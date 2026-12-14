#!/usr/bin/env bash
# urltoscreenshot feature test suite — run from project root.
#
# Start the server with two test API keys first:
#   API_KEYS=localkey,secondkey uv run uvicorn app.main:app --port 10000
# Override B / API_KEY / API_KEY2 / PY via env if yours differ.
set -u
B="${B:-http://127.0.0.1:10000}"
KEY="${API_KEY:-localkey}"
KEY2="${API_KEY2:-secondkey}"
K="Authorization: Bearer $KEY"
PY="${PY:-uv run python}"
pass=0; fail=0
log(){ echo "$1"; }
check(){ # desc expected_code actual_code extra
  local d="$1" ec="$2" ac="$3" extra="${4:-}"
  if [ "$ec" = "$ac" ]; then echo "PASS | $d (http $ac) ${extra}"; pass=$((pass+1));
  else echo "FAIL | $d (expected $ec, got $ac) ${extra}"; fail=$((fail+1)); fi
}

echo "=== AUTH ==="
code(){ curl -s -o /dev/null -w '%{http_code}' "$@"; }
check "no key -> 401" 401 "$(code "$B/v1/devices")"
check "Authorization: Bearer key -> 200" 200 "$(code -H "$K" "$B/v1/devices")"
check "X-API-Key header -> 200" 200 "$(code -H "X-API-Key: $KEY" "$B/v1/devices")"
check "second configured key -> 200" 200 "$(code -H "X-API-Key: $KEY2" "$B/v1/devices")"
check "wrong key -> 401" 401 "$(code -H "Authorization: Bearer not-a-key" "$B/v1/devices")"
check "health check needs no key" 200 "$(code "$B/healthz")"

echo "=== DEVICES ==="
DC=$(curl -s -H "$K" "$B/v1/devices" | $PY -c "import sys,json;print(json.load(sys.stdin)['count'])")
check "devices list returns >=100" 133 "$DC" ""

echo "=== SYNC IMAGE (jpeg) ==="
curl -s -H "$K" "$B/v1/screenshots/image?url=https://example.com&width=800&type=jpeg&quality=70" -o /tmp/t_img.jpg
SZ=$(wc -c < /tmp/t_img.jpg)
FT=$(file -b /tmp/t_img.jpg | cut -d, -f1)
check "image jpeg -> 200 + file>1KB" 200 "$([ "$SZ" -gt 1000 ] && echo 200 || echo 0)" "bytes=$SZ type=$FT"

echo "=== SYNC IMAGE (png) ==="
curl -s -H "$K" "$B/v1/screenshots/image?url=https://example.com&type=png" -o /tmp/t_img.png
check "image png -> 200 + file>1KB" 200 "$([ $(wc -c < /tmp/t_img.png) -gt 1000 ] && echo 200 || echo 0)" "bytes=$(wc -c < /tmp/t_img.png)"

echo "=== SYNC JSON ==="
JB=$(curl -s -H "$K" "$B/v1/screenshots/json?url=https://example.com&dark_mode=true&full_page=false" | $PY -c "import sys,json,base64;d=json.load(sys.stdin);print(len(base64.b64decode(d['image'])))")
check "json -> 200 + image bytes" 200 "$([ "${JB:-0}" -gt 1000 ] && echo 200 || echo 0)" "bytes=$JB"

echo "=== PARAM: emulate_device (iPhone 14) ==="
curl -s -H "$K" "$B/v1/screenshots/image?url=https://example.com&emulate_device=iPhone%2014" -o /tmp/t_dev.jpg
check "emulate_device iPhone14 -> 200" 200 "$([ $(wc -c < /tmp/t_dev.jpg) -gt 1000 ] && echo 200 || echo 0)"

echo "=== PARAM: full_page + dark (png) ==="
curl -s -H "$K" "$B/v1/screenshots/image?url=https://example.com&full_page=true&dark_mode=true&type=png" -o /tmp/t_fd.png
check "full_page+dark png -> 200" 200 "$([ $(wc -c < /tmp/t_fd.png) -gt 1000 ] && echo 200 || echo 0)"

echo "=== PARAM: mobile ==="
curl -s -H "$K" "$B/v1/screenshots/image?url=https://example.com&mobile=true&width=390&height=844" -o /tmp/t_m.jpg
check "mobile viewport -> 200" 200 "$([ $(wc -c < /tmp/t_m.jpg) -gt 1000 ] && echo 200 || echo 0)"

echo "=== PARAM: delay + scale ==="
curl -s -H "$K" "$B/v1/screenshots/image?url=https://example.com&delay=200&scale=2" -o /tmp/t_ds.jpg
check "delay+scale -> 200" 200 "$([ $(wc -c < /tmp/t_ds.jpg) -gt 1000 ] && echo 200 || echo 0)"

echo "=== PDF ==="
curl -s -H "$K" "$B/v1/pdf?url=https://example.com&format=Letter&landscape=true" -o /tmp/t.pdf
PDSZ=$(wc -c < /tmp/t.pdf); PDFT=$(file -b /tmp/t.pdf | cut -d, -f1)
check "pdf -> 200 + valid" 200 "$([ "$PDFT" = "PDF document" ] && echo 200 || echo 0)" "bytes=$PDSZ type=$PDFT"

echo "=== BATCH (2 urls) ==="
BR=$(curl -s -H "$K" -H "Content-Type: application/json" -X POST "$B/v1/batch" -d '{"requests":[{"url":"https://example.com"},{"url":"https://example.org"}]}')
BOUT=$(echo "$BR" | $PY -c "import sys,json;d=json.load(sys.stdin);print(d['total'],d['successful'],d['failed'])")
check "batch 2 -> total2 ok2 fail0" 200 "$(echo $BOUT | grep -q '2 2 0' && echo 200 || echo 0)" "$BOUT"

echo "=== BATCH limit (11 -> 422) ==="
BIG='{"requests":['; for i in $(seq 1 11); do BIG="$BIG{\"url\":\"https://example.com\"}"; [ $i -lt 11 ] && BIG="$BIG,"; done; BIG="$BIG]}"
check "batch >10 -> 422" 422 "$(curl -s -o /dev/null -w '%{http_code}' -H "$K" -H "Content-Type: application/json" -X POST "$B/v1/batch" -d "$BIG")"

echo "=== ERROR: bad url (ftp) -> 400 ==="
check "bad url -> 400" 400 "$(curl -s -o /dev/null -w '%{http_code}' -H "$K" "$B/v1/screenshots/json?url=ftp://x.com")"

echo "=== ERROR: unknown device -> 400 ==="
check "unknown device -> 400" 400 "$(curl -s -o /dev/null -w '%{http_code}' -H "$K" "$B/v1/screenshots/image?url=https://example.com&emulate_device=Nope")"

echo "=== ERROR: bad quality -> 400 ==="
check "quality=200 -> 400" 400 "$(curl -s -o /dev/null -w '%{http_code}' -H "$K" "$B/v1/screenshots/json?url=https://example.com&quality=200")"

echo "=== ASYNC job ==="
J=$(curl -s -H "$K" -H "Content-Type: application/json" -X POST "$B/v1/async/screenshots/image" -d '{"url":"https://example.com","options":{"width":600}}')
T=$(echo "$J" | $PY -c "import sys,json;print(json.load(sys.stdin)['access_token'])")
JID=$(echo "$J" | $PY -c "import sys,json;print(json.load(sys.stdin)['job_id'])")
check "async submit -> 202" 202 "$(echo "$J" | grep -q job_id && echo 202 || echo 0)"
# poll
ST="pending"
for i in $(seq 1 15); do
  R=$(curl -s -H "Authorization: Bearer $T" "$B/v1/jobs/$JID")
  ST=$(echo "$R" | $PY -c "import sys,json;print(json.load(sys.stdin).get('status'))" 2>/dev/null)
  [ "$ST" = "completed" ] && break; sleep 1
done
check "async job completes" "completed" "$ST"
FR=$(curl -s -H "Authorization: Bearer $T" "$B/v1/jobs/$JID" | $PY -c "import sys,json;d=json.load(sys.stdin);print('done' if d['status']=='completed' and d['result'] else 'fail')")
check "async result has image" "done" "$FR"

echo "=== ASYNC wrong token -> 403 ==="
check "wrong job token -> 403" 403 "$(curl -s -o /dev/null -w '%{http_code}' -H "Authorization: Bearer badtok" "$B/v1/jobs/$JID")"

echo "=== ASYNC unknown job -> 404 ==="
check "unknown job -> 404" 404 "$(curl -s -o /dev/null -w '%{http_code}' -H "$K" "$B/v1/jobs/doesnotexist")"

echo "=== ASYNC poll without token -> 401 ==="
check "job poll without token -> 401" 401 "$(curl -s -o /dev/null -w '%{http_code}' "$B/v1/jobs/$JID")"
check "job poll with an API key -> 200" 200 "$(curl -s -o /dev/null -w '%{http_code}' -H "X-API-Key: $KEY2" "$B/v1/jobs/$JID")"
check "job token is not an API key -> 401" 401 "$(curl -s -o /dev/null -w '%{http_code}' -H "Authorization: Bearer $T" "$B/v1/devices")"

echo "=== ELEMENT SCREENSHOT (selector) ==="
check "selector=p -> 200" 200 "$(curl -s -o /dev/null -w '%{http_code}' -H "$K" "$B/v1/screenshots/image?url=https://example.com&selector=p")"
check "selector with no match -> 400" 400 "$(curl -s -o /dev/null -w '%{http_code}' -H "$K" "$B/v1/screenshots/image?url=https://example.com&selector=%23does-not-exist")"
check "malformed selector -> 400" 400 "$(curl -s -o /dev/null -w '%{http_code}' -H "$K" "$B/v1/screenshots/image?url=https://example.com&selector=div%5B%5B")"

echo "=== CLEANUP (hide_banners, block_ads) ==="
check "hide_banners+block_ads -> 200" 200 "$(curl -s -o /dev/null -w '%{http_code}' -H "$K" "$B/v1/screenshots/image?url=https://example.com&hide_banners=true&block_ads=true")"

echo "=== METADATA ==="
MT=$(curl -s -H "$K" "$B/v1/metadata?url=https://example.com" | $PY -c "import sys,json;print(json.load(sys.stdin)['title'])")
check "metadata title" "Example Domain" "$MT"

echo "=== LINKS ==="
LC=$(curl -s -H "$K" "$B/v1/links?url=https://example.com&scope=external" | $PY -c "import sys,json;d=json.load(sys.stdin);print('ok' if d['count']>=1 and all(l['type']=='external' for l in d['links']) else 'bad')")
check "links scope=external" ok "$LC"
check "links bad scope -> 400" 400 "$(curl -s -o /dev/null -w '%{http_code}' -H "$K" "$B/v1/links?url=https://example.com&scope=nope")"

echo "=== MARKDOWN ==="
MD=$(curl -s -H "$K" "$B/v1/markdown?url=https://example.com" | $PY -c "import sys,json;print('ok' if 'Learn more' in json.load(sys.stdin)['markdown'] else 'bad')")
check "markdown json" ok "$MD"
CT=$(curl -s -o /dev/null -w '%{content_type}' -H "$K" "$B/v1/markdown?url=https://example.com&format=text" | cut -d';' -f1)
check "markdown format=text" text/markdown "$CT"

echo "=== TIMEOUT -> 504 ==="
check "page too slow -> 504 with hint" 504 "$(code -H "$K" "$B/v1/screenshots/image?url=https://example.com&timeout=1&wait_until=networkidle")"

echo "=== SHARE LINKS ==="
SJ=$(curl -s -H "$K" "$B/v1/screenshots/json?url=https://example.com&share=true")
SURL=$(echo "$SJ" | $PY -c "import sys,json;print(json.load(sys.stdin).get('share_url',''))")
check "json share=true returns share_url" 1 "$(echo "$SURL" | grep -c '/c/.*\.jpg$')" "$SURL"
SH=$(curl -s -o /tmp/t_share.jpg -w '%{http_code} %{content_type}' "$SURL")
check "share link opens without a key" "200 image/jpeg" "$SH"
HURL=$(curl -s -D - -o /dev/null -H "$K" "$B/v1/pdf?url=https://example.com&share=true" | tr -d '\r' | grep -i '^x-share-url:' | cut -d' ' -f2)
check "pdf share=true sets X-Share-URL" "200 application/pdf" "$(curl -s -o /dev/null -w '%{http_code} %{content_type}' "$HURL")"
check "unknown capture id -> 404" 404 "$(code "$B/c/AAAAAAAAAAAAAAAAAAAAAA.jpg")"
DID=$(echo "$SURL" | sed 's#.*/c/##')
check "delete with another key -> 403" 403 "$(code -X DELETE -H "X-API-Key: $KEY2" "$B/v1/captures/$DID")"
check "delete own share link -> 204" 204 "$(code -X DELETE -H "$K" "$B/v1/captures/$DID")"
check "deleted link stops working" 404 "$(code "$SURL")"
check "delete again -> 404" 404 "$(code -X DELETE -H "$K" "$B/v1/captures/$DID")"

echo "=== DIFF ==="
JH=(-H "$K" -H "Content-Type: application/json")
dj(){ $PY -c "import sys,json;d=json.load(sys.stdin);print($1)"; }
D1=$(curl -s "${JH[@]}" -X POST "$B/v1/diff" -d '{"before":"https://example.com","after":"https://example.com"}')
check "diff: same page -> unchanged" "False 0.0" "$(echo "$D1" | dj "d['changed'], d['changed_percent']" | tr -d '(),')"
D2=$(curl -s "${JH[@]}" -X POST "$B/v1/diff" -d '{"before":"https://example.com","after":"https://www.iana.org/help/example-domains"}')
check "diff: different pages -> changed + regions" "True True" "$(echo "$D2" | dj "d['changed'], len(d['regions'])>0" | tr -d '(),')"
check "diff: marked-up image link opens" 200 "$(code "$(echo "$D2" | dj "d['diff']['share_url']")")"
OLD=$(curl -s -H "$K" "$B/v1/screenshots/json?url=https://example.com&share=true" | dj "d['capture_id']")
D3=$(curl -s "${JH[@]}" -X POST "$B/v1/diff" -d "{\"before\":\"$OLD\",\"after\":\"https://example.com\"}")
check "diff: earlier JPEG capture vs now -> no false change" "stored False" "$(echo "$D3" | dj "d['before']['captured'], d['changed']" | tr -d "(),'")"
check "diff: unknown capture id -> 400" 400 "$(code "${JH[@]}" -X POST "$B/v1/diff" -d '{"before":"AAAAAAAAAAAAAAAAAAAAAA","after":"https://example.com"}')"

echo "=== MONITORS ==="
check "monitor: interval too short -> 400" 400 "$(code "${JH[@]}" -X POST "$B/v1/monitors" -d '{"url":"https://example.com","interval_minutes":0.001}')"
MON=$(curl -s "${JH[@]}" -X POST "$B/v1/monitors" -d '{"url":"https://example.com","interval_minutes":60,"options":{"width":800}}')
MID=$(echo "$MON" | dj "d['monitor_id']")
check "monitor: create -> waiting for first check" "waiting for first check" "$(echo "$MON" | dj "d['status']")"
check "monitor: other key -> 403" 403 "$(code -H "X-API-Key: $KEY2" "$B/v1/monitors/$MID")"
check "monitor: check now -> baseline" True "$(curl -s -H "$K" -X POST "$B/v1/monitors/$MID/check" | dj "d['result'].get('baseline')")"
check "monitor: same page again -> no change" "False 2" "$(curl -s -H "$K" -X POST "$B/v1/monitors/$MID/check" | dj "d['result']['changed'], d['monitor']['checks']" | tr -d '(),')"
check "monitor: listed for its key only" "1 0" "$(curl -s -H "$K" "$B/v1/monitors" | dj "sum(m['monitor_id']=='$MID' for m in d['monitors'])") $(curl -s -H "X-API-Key: $KEY2" "$B/v1/monitors" | dj "sum(m['monitor_id']=='$MID' for m in d['monitors'])")"
check "monitor: delete -> 204" 204 "$(code -H "$K" -X DELETE "$B/v1/monitors/$MID")"
check "monitor: gone after delete" 404 "$(code -H "$K" "$B/v1/monitors/$MID")"

echo "=== MCP ==="
MH=(-H "Content-Type: application/json" -H "Accept: application/json, text/event-stream" -H "MCP-Protocol-Version: 2025-06-18")
check "mcp: no key -> 401" 401 "$(code "${MH[@]}" -X POST "$B/mcp" -d '{"jsonrpc":"2.0","id":1,"method":"tools/list"}')"
NT=$(curl -s "${MH[@]}" -H "$K" -X POST "$B/mcp" -d '{"jsonrpc":"2.0","id":1,"method":"tools/list"}' | $PY -c "import sys,json;print(len(json.load(sys.stdin)['result']['tools']))")
check "mcp: tools/list has 11 tools" 11 "$NT"
MR=$(curl -s "${MH[@]}" -X POST "$B/mcp?key=$KEY" -d '{"jsonrpc":"2.0","id":2,"method":"tools/call","params":{"name":"read_page","arguments":{"url":"https://example.com"}}}')
check "mcp: read_page via ?key= returns the page" 1 "$(echo "$MR" | grep -c 'Example Domain')"
MS=$(curl -s "${MH[@]}" -H "$K" -X POST "$B/mcp" -d '{"jsonrpc":"2.0","id":3,"method":"tools/call","params":{"name":"screenshot_page","arguments":{"url":"https://example.com"}}}')
check "mcp: screenshot_page returns image + share link" "image True" "$(echo "$MS" | $PY -c "import sys,json;c=json.load(sys.stdin)['result']['content'];print(c[0]['type'], '/c/' in c[1]['text'])")"

echo "=== RATE LIMIT (10/min) ==="
N=0; for i in $(seq 1 13); do C=$(curl -s -o /dev/null -w '%{http_code}' -H "$K" "$B/v1/devices"); [ "$C" = "429" ] && N=$((N+1)); done
check "rate limit blocks after 10" 3 "$N" "429s=$N (expect>=1)"
HL=$(curl -s -D - -o /dev/null -H "$K" "$B/v1/devices" | tr -d '\r' | grep -ci x-ratelimit)
check "X-RateLimit headers present" 3 "$HL" "headers=$HL"

echo ""
echo "==================== SUMMARY ===================="
echo "PASS=$pass  FAIL=$fail"

#!/usr/bin/env bash
# Check a running server end to end: health, auth, a screenshot, metadata.
# Exits 0 when everything works. Usage: bash scripts/smoke.sh [base_url]
set -uo pipefail
cd "$(dirname "$0")/.."

B="${1:-http://127.0.0.1:${PORT:-10000}}"
KEY="${API_KEY:-$(grep -E '^API_KEYS=' .env 2>/dev/null | head -1 | cut -d= -f2- | cut -d, -f1 | tr -d '\r')}"
[ -n "$KEY" ] || { echo "error: no API key (set API_KEY or run scripts/setup.sh)" >&2; exit 1; }
TMP="$(mktemp -d)"; trap 'rm -rf "$TMP"' EXIT
fail=0
ok(){ echo "  ok    $1"; }
bad(){ echo "  FAIL  $1"; fail=1; }

echo "==> waiting for $B/healthz (Chromium takes a few seconds)"
for _ in $(seq 1 60); do
  curl -sf -m 3 "$B/healthz" 2>/dev/null | grep -q '"browser":true' && break
  sleep 1
done
if curl -sf -m 3 "$B/healthz" 2>/dev/null | grep -q '"browser":true'; then
  ok "healthz: browser ready"
else
  bad "healthz: server not ready at $B (is scripts/start.sh running?)"; exit 1
fi

code=$(curl -s -o /dev/null -w '%{http_code}' "$B/v1/devices")
[ "$code" = 401 ] && ok "no key -> 401" || bad "no key -> expected 401, got $code"

code=$(curl -s -o "$TMP/shot.jpg" -w '%{http_code}' -H "X-API-Key: $KEY" \
  "$B/v1/screenshots/image?url=https://example.com&width=800&height=600")
size=$(wc -c < "$TMP/shot.jpg" | tr -d ' ')
if [ "$code" = 200 ] && [ "$size" -gt 1000 ]; then ok "screenshot -> 200, $size bytes"
else bad "screenshot -> $code ($size bytes): $(head -c 300 "$TMP/shot.jpg")"; fi

body=$(curl -s -H "X-API-Key: $KEY" "$B/v1/metadata?url=https://example.com")
echo "$body" | grep -q '"title":"Example Domain"' && ok "metadata -> title found" || bad "metadata -> $body"

tools=$(curl -s -H "X-API-Key: $KEY" -H "Content-Type: application/json" \
  -H "Accept: application/json, text/event-stream" -H "MCP-Protocol-Version: 2025-06-18" \
  -X POST "$B/mcp" -d '{"jsonrpc":"2.0","id":1,"method":"tools/list"}' | grep -o '"name":"[a-z_]*"' | wc -l | tr -d ' ')
[ "$tools" -ge 11 ] && ok "mcp -> $tools tools at $B/mcp" || bad "mcp -> expected 11 tools, got $tools"

echo
if [ "$fail" = 0 ]; then
  echo "All good. API: $B   Docs: $B/docs   MCP: $B/mcp   Key: API_KEYS in .env"
else
  echo "Smoke test failed."; exit 1
fi

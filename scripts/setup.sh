#!/usr/bin/env bash
# One-shot local setup: Python env, dependencies, Chromium, and a .env with a
# fresh API key. Safe to re-run. Needs uv: https://docs.astral.sh/uv/
set -euo pipefail
cd "$(dirname "$0")/.."

if ! command -v uv >/dev/null 2>&1; then
  echo "error: uv is not installed." >&2
  echo "  macOS/Linux: curl -LsSf https://astral.sh/uv/install.sh | sh" >&2
  echo "  Windows:     powershell -ExecutionPolicy ByPass -c \"irm https://astral.sh/uv/install.ps1 | iex\"" >&2
  exit 1
fi

echo "==> Python 3.12 virtualenv (.venv)"
[ -d .venv ] || uv venv --python 3.12

echo "==> Python dependencies"
uv pip install -r requirements.txt

echo "==> Chromium for Playwright"
uv run playwright install chromium chromium-headless-shell

if [ ! -f .env ]; then
  echo "==> .env with a new API key"
  key=$(uv run python -c "import secrets; print(secrets.token_urlsafe(32))")
  sed "s|^API_KEYS=.*|API_KEYS=$key|" .env.example > .env
else
  echo "==> .env already exists, keeping it"
fi

echo
echo "Setup complete."
echo "  Start:  bash scripts/start.sh   (http://127.0.0.1:${PORT:-10000})"
echo "  Check:  bash scripts/smoke.sh"
echo "  Key:    API_KEYS in .env"

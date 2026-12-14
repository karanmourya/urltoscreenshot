#!/usr/bin/env bash
# Run the API in the foreground with settings from .env.
# PORT (default 10000) and HOST (default 127.0.0.1) can be overridden.
set -euo pipefail
cd "$(dirname "$0")/.."

if [ ! -f .env ]; then
  echo "error: no .env. Run: bash scripts/setup.sh" >&2
  exit 1
fi

# No --reload: on Windows it switches asyncio to a loop that can't start
# Chromium's subprocess, and startup fails with NotImplementedError.
exec uv run uvicorn app.main:app --host "${HOST:-127.0.0.1}" --port "${PORT:-10000}" --env-file .env

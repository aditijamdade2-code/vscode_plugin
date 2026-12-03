#!/usr/bin/env bash
set -e
cd "$(dirname "$0")"
export LYRA_HEADLESS=1
export PORT="${PORT:-8000}"
echo "Starting Lyra AI GPU API on 0.0.0.0:${PORT}..."
python3 app.py

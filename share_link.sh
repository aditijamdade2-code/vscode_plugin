#!/usr/bin/env bash
# ========================================================
#    Lyra AI Shareable Public Link Generator (macOS & Linux)
# ========================================================

set -e

SOURCE="${BASH_SOURCE[0]}"
while [ -h "$SOURCE" ]; do
  DIR="$( cd -P "$( dirname "$SOURCE" )" >/dev/null 2>&1 && pwd )"
  SOURCE="$(readlink "$SOURCE")"
  [[ $SOURCE != /* ]] && SOURCE="$DIR/$SOURCE"
done
ROOT_DIR="$( cd -P "$( dirname "$SOURCE" )" >/dev/null 2>&1 && pwd )"

# Activate virtualenv if present
if [ -f "$ROOT_DIR/venv/bin/activate" ]; then
  source "$ROOT_DIR/venv/bin/activate"
elif [ -f "$ROOT_DIR/backend/venv/bin/activate" ]; then
  source "$ROOT_DIR/backend/venv/bin/activate"
fi

PYTHON_CMD="python3"
if ! command -v python3 >/dev/null 2>&1; then
  if command -v python >/dev/null 2>&1; then
    PYTHON_CMD="python"
  else
    echo "[ERROR] Python 3 not found."
    exit 1
  fi
fi

cd "$ROOT_DIR"
exec $PYTHON_CMD share_tunnel.py

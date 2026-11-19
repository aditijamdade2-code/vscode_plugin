#!/usr/bin/env bash
# ========================================================
#    Lyra AI Platform — 1-Click Master Runner (macOS & Linux)
# ========================================================

set -e

SOURCE="${BASH_SOURCE[0]}"
while [ -h "$SOURCE" ]; do
  DIR="$( cd -P "$( dirname "$SOURCE" )" >/dev/null 2>&1 && pwd )"
  SOURCE="$(readlink "$SOURCE")"
  [[ $SOURCE != /* ]] && SOURCE="$DIR/$SOURCE"
done
ROOT_DIR="$( cd -P "$( dirname "$SOURCE" )" >/dev/null 2>&1 && pwd )"
cd "$ROOT_DIR"

# Ensure execute permissions on all shell scripts
chmod +x "$ROOT_DIR"/*.sh 2>/dev/null || true

# Activate virtualenv if present
if [ -f "$ROOT_DIR/venv/bin/activate" ]; then
  source "$ROOT_DIR/venv/bin/activate"
elif [ -f "$ROOT_DIR/backend/venv/bin/activate" ]; then
  source "$ROOT_DIR/backend/venv/bin/activate"
fi

# Locate Python 3
PYTHON_BIN="python3"
if ! command -v python3 >/dev/null 2>&1; then
  if command -v python >/dev/null 2>&1; then
    PYTHON_BIN="python"
  else
    echo "[ERROR] Python 3 is required. Please install Python 3."
    exit 1
  fi
fi

exec $PYTHON_BIN how_to_run.py "$@"

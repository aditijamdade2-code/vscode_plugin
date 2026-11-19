#!/usr/bin/env bash
# ========================================================
#   AreneSha AI Labs - YOLOv8 Vision Platform (macOS & Linux)
# ========================================================

set -e

SOURCE="${BASH_SOURCE[0]}"
while [ -h "$SOURCE" ]; do
  DIR="$( cd -P "$( dirname "$SOURCE" )" >/dev/null 2>&1 && pwd )"
  SOURCE="$(readlink "$SOURCE")"
  [[ $SOURCE != /* ]] && SOURCE="$DIR/$SOURCE"
done
ROOT_DIR="$( cd -P "$( dirname "$SOURCE" )" >/dev/null 2>&1 && pwd )"

echo "========================================================"
echo "       AreneSha AI Labs - YOLOv8 Vision Platform        "
echo "       Operating System: $(uname -s) ($(uname -m))      "
echo "========================================================"
echo ""

# Free port 8000
if command -v lsof >/dev/null 2>&1; then
  PID=$(lsof -ti :8000 2>/dev/null || true)
  if [ -n "$PID" ]; then
    kill -9 $PID 2>/dev/null || true
  fi
elif command -v fuser >/dev/null 2>&1; then
  fuser -k 8000/tcp 2>/dev/null || true
fi
sleep 1

# Activate virtualenv if present
if [ -f "$ROOT_DIR/venv/bin/activate" ]; then
  source "$ROOT_DIR/venv/bin/activate"
elif [ -f "$ROOT_DIR/backend/venv/bin/activate" ]; then
  source "$ROOT_DIR/backend/venv/bin/activate"
fi

PYTHON_CMD=""
if command -v python3 >/dev/null 2>&1; then
  PYTHON_CMD="python3"
elif command -v python >/dev/null 2>&1; then
  PYTHON_CMD="python"
else
  echo "[ERROR] Python 3 not found."
  exit 1
fi

cd "$ROOT_DIR/backend"
echo "Launching Vision Platform on http://127.0.0.1:8000 ..."
exec $PYTHON_CMD app.py

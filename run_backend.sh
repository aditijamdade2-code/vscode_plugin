#!/usr/bin/env bash
# ========================================================
#        AreneSha AI Labs - Lyra CPU Engine (macOS & Linux)
# ========================================================

set -e

# Resolve script directory (handles symlinks)
SOURCE="${BASH_SOURCE[0]}"
while [ -h "$SOURCE" ]; do
  DIR="$( cd -P "$( dirname "$SOURCE" )" >/dev/null 2>&1 && pwd )"
  SOURCE="$(readlink "$SOURCE")"
  [[ $SOURCE != /* ]] && SOURCE="$DIR/$SOURCE"
done
ROOT_DIR="$( cd -P "$( dirname "$SOURCE" )" >/dev/null 2>&1 && pwd )"

echo "========================================================"
echo "       AreneSha AI Labs - Lyra CPU Engine               "
echo "       Operating System: $(uname -s) ($(uname -m))      "
echo "========================================================"
echo ""

# 1. Check and free Port 8000
echo "Checking and freeing Port 8000..."
if command -v lsof >/dev/null 2>&1; then
  PID=$(lsof -ti :8000 2>/dev/null || true)
  if [ -n "$PID" ]; then
    echo "Stopping existing process on Port 8000 (PID: $PID)..."
    kill -9 $PID 2>/dev/null || true
  fi
elif command -v fuser >/dev/null 2>&1; then
  fuser -k 8000/tcp 2>/dev/null || true
fi
sleep 1

# 2. Check for virtual environment
if [ -f "$ROOT_DIR/venv/bin/activate" ]; then
  echo "Activating virtual environment ($ROOT_DIR/venv)..."
  source "$ROOT_DIR/venv/bin/activate"
elif [ -f "$ROOT_DIR/backend/venv/bin/activate" ]; then
  echo "Activating virtual environment ($ROOT_DIR/backend/venv)..."
  source "$ROOT_DIR/backend/venv/bin/activate"
fi

# 3. Locate Python executable
PYTHON_CMD=""
if command -v python3 >/dev/null 2>&1; then
  PYTHON_CMD="python3"
elif command -v python >/dev/null 2>&1; then
  PYTHON_CMD="python"
else
  echo "[ERROR] Python 3 was not found in PATH."
  echo "Please install Python 3 (e.g., 'brew install python' on macOS or 'sudo apt install python3' on Ubuntu/Debian)."
  exit 1
fi

echo "Using Python: $($PYTHON_CMD --version) ($PYTHON_CMD)"
cd "$ROOT_DIR/backend"

echo "Starting Lyra CPU Engine on http://127.0.0.1:8000 ..."
exec $PYTHON_CMD app.py

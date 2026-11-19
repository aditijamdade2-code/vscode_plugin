#!/usr/bin/env bash
# ========================================================
#    Lyra AI Platform — Automated Setup (macOS & Linux)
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

OS_NAME="$(uname -s)"
ARCH_NAME="$(uname -m)"

echo "========================================================"
echo "      Lyra AI Platform — Environment Setup             "
echo "      Detected OS: $OS_NAME ($ARCH_NAME)                "
echo "========================================================"
echo ""

# 1. Check Python 3
PYTHON_BIN=""
if command -v python3 >/dev/null 2>&1; then
  PYTHON_BIN="python3"
elif command -v python >/dev/null 2>&1; then
  PYTHON_BIN="python"
else
  echo "[ERROR] Python 3 was not found."
  if [ "$OS_NAME" = "Darwin" ]; then
    echo "Please install Python using Homebrew: brew install python"
  else
    echo "Please install Python 3: sudo apt install python3 python3-venv python3-pip (or distro equivalent)"
  fi
  exit 1
fi

PY_VER=$($PYTHON_BIN -c "import sys; print(f'{sys.version_info.major}.{sys.version_info.minor}')")
echo "✓ Found Python $PY_VER ($($PYTHON_BIN --version))"

# 2. Create or verify Python virtual environment
VENV_DIR="$ROOT_DIR/venv"
if [ ! -d "$VENV_DIR" ]; then
  echo "Creating Python virtual environment in ./venv ..."
  $PYTHON_BIN -m venv "$VENV_DIR"
fi

echo "Activating virtual environment..."
source "$VENV_DIR/bin/activate"

# 3. Upgrade pip
echo "Upgrading pip..."
pip install --upgrade pip setuptools wheel -q

# 4. Install Dependencies based on Operating System
echo ""
echo "Installing dependencies..."
if [ "$OS_NAME" = "Darwin" ]; then
  echo "Detected macOS: Installing native Apple Silicon / Intel PyTorch..."
  pip install -r "$ROOT_DIR/backend/requirements-macos.txt"
elif command -v nvidia-smi >/dev/null 2>&1; then
  echo "Detected Linux with NVIDIA GPU: Installing PyTorch with CUDA acceleration..."
  pip install -r "$ROOT_DIR/backend/requirements-gpu.txt"
else
  echo "Detected Linux ($ARCH_NAME): Installing Linux CPU dependencies..."
  pip install -r "$ROOT_DIR/backend/requirements-linux.txt"
fi

# 5. Make all shell scripts executable
chmod +x "$ROOT_DIR"/*.sh 2>/dev/null || true

echo ""
echo "========================================================"
echo "✓ Setup Complete! Lyra AI Platform is ready to use."
echo "========================================================"
echo ""
echo "Quick Commands:"
echo "  1. Start the Backend:   ./run_backend.sh"
echo "  2. Install VS Code Extension: ./install_plugin.sh"
echo "  3. Generate Share Link: ./share_link.sh"
echo ""

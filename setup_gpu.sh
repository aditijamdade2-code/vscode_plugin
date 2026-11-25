#!/usr/bin/env bash
# ========================================================
#    Lyra AI Platform — 1-Click GPU Setup (Ubuntu 22.04)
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

echo "========================================================================"
echo "    ARENESHA AI LABS — LYRA GPU PLATFORM SETUP (Ubuntu 22.04 / CUDA)   "
echo "========================================================================"
echo ""

# 1. Verify NVIDIA Driver & GPU
echo "[1/5] Checking NVIDIA GPU hardware..."
if command -v nvidia-smi >/dev/null 2>&1; then
  echo "[OK] NVIDIA Driver detected:"
  nvidia-smi --query-gpu=name,driver_version,memory.total --format=csv,noheader
  echo ""
else
  echo "[WARNING] nvidia-smi was not found!"
  echo "Please ensure NVIDIA proprietary drivers are installed on this machine:"
  echo "  sudo apt update && sudo apt install -y ubuntu-drivers-common"
  echo "  sudo ubuntu-drivers autoinstall"
  echo "Continuing with installation..."
  echo ""
fi

# 2. Check Python 3
echo "[2/5] Checking Python 3..."
PYTHON_BIN="python3"
if ! command -v python3 >/dev/null 2>&1; then
  echo "[ERROR] Python 3 is not installed. Run: sudo apt install -y python3 python3-pip python3-venv"
  exit 1
fi
echo "[OK] Found $($PYTHON_BIN --version)"

# 3. Create or reuse virtual environment
echo "[3/5] Setting up Python virtual environment..."
VENV_DIR="$ROOT_DIR/venv"
if [ ! -d "$VENV_DIR" ]; then
  $PYTHON_BIN -m venv "$VENV_DIR"
fi
source "$VENV_DIR/bin/activate"
pip install --upgrade pip setuptools wheel -q

# 4. Install PyTorch with CUDA 12.4 & all GPU dependencies
echo "[4/5] Installing PyTorch with CUDA acceleration (this may take a minute)..."
pip install -r "$ROOT_DIR/backend/requirements-gpu.txt"

# 5. Verify PyTorch CUDA
echo ""
echo "[5/5] Verifying PyTorch CUDA acceleration..."
python -c "
import torch
print('--------------------------------------------------------')
print('PyTorch Version: ', torch.__version__)
print('CUDA Available:  ', torch.cuda.is_available())
if torch.cuda.is_available():
    print('GPU Device Name: ', torch.cuda.get_device_name(0))
    print('Device Count:    ', torch.cuda.device_count())
    props = torch.cuda.get_device_properties(0)
    print('VRAM:            ', round(props.total_memory / (1024**3), 2), 'GB')
    print('CUDA Version:    ', torch.version.cuda)
    print('[OK] NVIDIA GPU ACCELERATION IS ACTIVE AND READY!')
else:
    print('[!] CUDA is not active. PyTorch will run in CPU fallback mode.')
print('--------------------------------------------------------')
"

# Set permissions
chmod +x "$ROOT_DIR"/*.sh 2>/dev/null || true

echo ""
echo "========================================================================"
echo "[OK] Setup Complete! Lyra GPU Platform is ready on your machine."
echo "========================================================================"
echo ""
echo "How to start the GPU Engine:"
echo "  ./run_backend.sh"
echo "  (or run: python run_app.py)"
echo ""
echo "Access from your local machine / browser:"
echo "  http://localhost:8000 (if local) or http://<GPU_MACHINE_IP>:8000"
echo "========================================================================"

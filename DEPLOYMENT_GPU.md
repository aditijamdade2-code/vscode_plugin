# Lyra AI Platform -- GPU Machine Deployment Guide (NVIDIA CUDA)

This guide provides end-to-end, step-by-step instructions for cloning, configuring, and launching the Lyra AI Platform (v1.3.4) on an **NVIDIA GPU machine** (Ubuntu 20.04/22.04/24.04 Linux or Windows 10/11) with full CUDA acceleration.

---

## 1. System Requirements & Hardware Prerequisites

| Component | Minimum Requirement | Recommended |
| :--- | :--- | :--- |
| **GPU** | NVIDIA GPU with compute capability >= 6.0 (GTX 1060+) | RTX 3060, RTX 4070/4080/4090, A100, T4, L4 |
| **VRAM** | 4 GB VRAM (Inference / Small Models) | 8 GB - 24 GB+ VRAM (Full Fine-Tuning, Seg/Pose/World) |
| **CUDA Driver** | NVIDIA Driver >= 525 (CUDA 12.0+) | NVIDIA Driver >= 535 or 550 (CUDA 12.4+) |
| **OS** | Ubuntu 22.04 LTS / Debian 12 / Windows 11 | Ubuntu 22.04 LTS (x86_64) |
| **Python** | Python 3.10.x or 3.11.x | Python 3.10.12 |
| **RAM** | 16 GB System Memory | 32 GB System Memory |
| **Storage** | 15 GB Free Disk Space | SSD NVMe |

---

## 2. Quickstart: 1-Click Automated Setup

### On Linux (Ubuntu / Debian):
```bash
# 1. Clone the repository
git clone https://github.com/arenesha/VsCode_demo.git
cd VsCode_demo

# 2. Make scripts executable and run automated GPU setup
chmod +x *.sh
./setup_gpu.sh

# 3. Start the backend server
./run_backend.sh
```

### On Windows (NVIDIA GPU):
```cmd
:: 1. Clone the repository
git clone https://github.com/arenesha/VsCode_demo.git
cd VsCode_demo

:: 2. Run automated GPU setup
setup_gpu.bat

:: 3. Start the backend server
run_backend.bat
```

---

## 3. Manual Step-by-Step Deployment (Linux / Ubuntu)

If you prefer installing manually or are deploying inside a headless cloud instance (AWS EC2, Lambda Labs, RunPod, GCP, Azure), follow these exact steps:

### Step 1: Verify NVIDIA Driver & CUDA
Ensure your NVIDIA driver is active:
```bash
nvidia-smi
```
If `nvidia-smi` is missing on Ubuntu, install drivers:
```bash
sudo apt update
sudo apt install -y ubuntu-drivers-common
sudo ubuntu-drivers autoinstall
sudo reboot
```

### Step 2: Install System Dependencies
Install Python 3 venv, build essentials, and OpenCV runtime libraries:
```bash
sudo apt update && sudo apt install -y \
    python3 \
    python3-pip \
    python3-venv \
    git \
    curl \
    libgl1 \
    libglib2.0-0 \
    ffmpeg
```

### Step 3: Clone Repository
```bash
git clone https://github.com/arenesha/VsCode_demo.git
cd VsCode_demo
```

### Step 4: Create and Activate Virtual Environment
```bash
python3 -m venv venv
source venv/bin/activate
pip install --upgrade pip setuptools wheel
```

### Step 5: Install CUDA PyTorch & AI Suite Dependencies
Install PyTorch compiled for CUDA 12.4 alongside the full Lyra AI engine suite:
```bash
pip install -r backend/requirements-gpu.txt
```

*(Optional: If your server uses CUDA 11.8 instead of 12.4, install with:)*
```bash
pip install torch torchvision --index-url https://download.pytorch.org/whl/cu118
pip install -r backend/requirements-gpu.txt --no-deps
pip install ultralytics flask flask-cors opencv-python pillow requests psutil pyyaml easyocr openai-whisper transformers onnx onnxruntime-gpu ml_dtypes
```

### Step 6: Verify GPU Acceleration in Python
Verify that PyTorch correctly recognizes your GPU:
```bash
python -c "
import torch
print('CUDA Available:', torch.cuda.is_available())
if torch.cuda.is_available():
    print('Device Name   :', torch.cuda.get_device_name(0))
    print('Device Count  :', torch.cuda.device_count())
    print('CUDA Version  :', torch.version.cuda)
"
```

### Step 7: Launch the Backend Server
Start the Flask application binding on port 8000:
```bash
cd backend
python app.py
```
Or from the project root:
```bash
python backend/app.py
```
The server will bind to `http://0.0.0.0:8000` and automatically detect `cuda:0`.

---

## 4. Accessing the Lyra AI Studio

### Method A: Local Browser Access
If the GPU machine is your local desktop or workstation:
- Open your browser to: **`http://localhost:8000`**

### Method B: Remote Cloud Server Access (SSH Port Forwarding)
If your GPU machine is running remotely in the cloud (RunPod, Lambda Labs, AWS EC2):
From your local laptop or client terminal, create an SSH tunnel:
```bash
ssh -L 8000:localhost:8000 user@<GPU_INSTANCE_IP>
```
Then open **`http://localhost:8000`** in your local browser.

### Method C: Zero-Config Public Tunnel (Built-In)
If you want to access the studio across the internet without opening firewall ports:
```bash
# On the GPU machine, run:
./share_link.sh
```
This generates a secure public HTTPS endpoint (e.g., `https://xxxx.loca.lt`) to open in any browser or in VS Code Simple Browser (`Ctrl+Shift+P` -> `Simple Browser: Show`).

---

## 5. Installing the VS Code Extension (v1.3.4)

The repository includes the pre-compiled, production-ready extension package: `extension/lyra-ai-1.3.4.vsix`.

### Installation Steps:
1. Ensure VS Code is installed.
2. Install the extension using the command line:
   ```bash
   code --install-extension extension/lyra-ai-1.3.4.vsix --force
   ```
3. Or inside the VS Code GUI:
   - Press `Ctrl+Shift+X` (Extensions view).
   - Click the `...` menu (top right of Extensions view) and select **Install from VSIX...**.
   - Browse to `extension/lyra-ai-1.3.4.vsix` and confirm installation.
4. Launch the AI Studio in VS Code:
   - Press `Ctrl+Shift+P` -> execute `Lyra AI: Launch Studio`.
   - Or click the **Lyra AI** icon on the left Activity Bar.

---

## 6. Multi-Modal GPU Acceleration Quick-Check

| Feature | Execution Path | GPU Acceleration Status |
| :--- | :--- | :--- |
| **YOLOv8 Inference** | Inference Studio (`/api/models/predict`) | Automatic fallback to `cuda:0` (~2-5ms per frame) |
| **Model Fine-Tuning** | Model Training (`/api/training/start`) | Full CUDA multi-worker acceleration with mixed precision (AMP) |
| **Whisper Transcription** | Whisper Speech Studio (`/api/whisper/transcribe`) | PyTorch CUDA execution with automatic audio chunking |
| **Local LLM Engine** | Chat & LLM Studio (`/api/llm/generate`) | GPU tensor offloading via HuggingFace Transformers |
| **Edge Quantization** | Edge Export Suite (`/api/models/export`) | Exports to ONNX, OpenVINO, TorchScript + side-by-side benchmark |

---

## 7. Common Troubleshooting

### 1. `torch.cuda.is_available()` returns `False`
- Verify that NVIDIA drivers are loaded: `nvidia-smi`.
- Confirm you installed the CUDA wheel, not the CPU wheel. Run:
  ```bash
  pip uninstall -y torch torchvision
  pip install torch torchvision --index-url https://download.pytorch.org/whl/cu124
  ```

### 2. `ImportError: libGL.so.1: cannot open shared object file` (Linux headless)
Install OpenGL dependencies:
```bash
sudo apt install -y libgl1 libglib2.0-0
```

### 3. Port 8000 already in use
The backend includes an automatic cross-platform port cleanup function. If another process is holding the port, kill it manually:
- Linux: `sudo fuser -k 8000/tcp`
- Windows: `netstat -ano | findstr :8000` -> `taskkill /PID <PID> /F`

### 4. Remote Firewall / Cloud Security Groups
If accessing directly via `http://<GPU_IP>:8000` without SSH tunneling, ensure inbound traffic on TCP port 8000 is permitted in your cloud provider's firewall / Security Group rules.

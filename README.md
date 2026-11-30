# Lyra AI Platform -- End-to-End Edge & GPU AI Studio

A production-ready AI developer suite and VS Code extension connecting **Computer Vision (YOLOv8 Detection, Segmentation, Pose, OBB, YOLO-World)**, **Whisper Neural Speech Transcription**, **Local LLM Document Reasoning**, **Dataset Training & Preflight Profiling**, and **Edge Quantization & Model Optimization (ONNX / OpenVINO / TorchScript)** directly inside Visual Studio Code and a local web studio.

---

## Quick Navigation
- [GPU Machine Deployment Guide (NVIDIA CUDA)](#gpu-machine-deployment-guide-nvidia-cuda)
- [Complete Step-by-Step GPU Setup](#complete-step-by-step-gpu-setup-ubuntu--linux)
- [Project Architecture](#project-architecture)
- [1-Click Local Launch (Windows / Linux / macOS)](#1-click-local-launch)
- [VS Code Extension Installation (v1.3.4)](#vs-code-extension-installation-v134)
- [Dedicated GPU Deployment Guide](DEPLOYMENT_GPU.md)

---

## GPU Machine Deployment Guide (NVIDIA CUDA)

When cloning this repository onto an **NVIDIA GPU machine** (Ubuntu 20.04/22.04/24.04 Linux or Windows 10/11 with RTX/GTX/A100/T4 GPUs):

### Automated 1-Click GPU Setup

#### On Ubuntu / Debian Linux:
```bash
# 1. Clone the repository
git clone https://github.com/arenesha/VsCode_demo.git
cd VsCode_demo

# 2. Grant script permissions and run automated GPU setup
chmod +x *.sh
./setup_gpu.sh

# 3. Launch the backend server
./run_backend.sh
```

#### On Windows (NVIDIA GPU):
```cmd
:: 1. Clone the repository
git clone https://github.com/arenesha/VsCode_demo.git
cd VsCode_demo

:: 2. Run automated GPU setup
setup_gpu.bat

:: 3. Launch the backend server
run_backend.bat
```

---

## Complete Step-by-Step GPU Setup (Ubuntu / Linux)

If you prefer installing step by step or are setting up on a remote cloud GPU instance (RunPod, Lambda Labs, AWS EC2, GCP, Azure), follow these exact commands:

### Step 1: Check NVIDIA Driver & GPU Availability
```bash
nvidia-smi
```
Confirm your driver version (recommended: >= 525) and GPU name.

### Step 2: Install System Packages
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

### Step 3: Clone the Repository
```bash
git clone https://github.com/arenesha/VsCode_demo.git
cd VsCode_demo
```

### Step 4: Create and Activate Python Virtual Environment
```bash
python3 -m venv venv
source venv/bin/activate
pip install --upgrade pip setuptools wheel
```

### Step 5: Install CUDA PyTorch & Suite Dependencies
```bash
pip install -r backend/requirements-gpu.txt
```
*(This installs PyTorch with CUDA 12.4 acceleration, Ultralytics, Flask, OpenCV, EasyOCR, Whisper, Transformers, ONNX, and ONNX Runtime GPU).*

### Step 6: Verify CUDA in Python
```bash
python -c "
import torch
print('CUDA Available:', torch.cuda.is_available())
if torch.cuda.is_available():
    print('GPU Device Name:', torch.cuda.get_device_name(0))
    print('Device Count   :', torch.cuda.device_count())
    print('VRAM           :', round(torch.cuda.get_device_properties(0).total_memory / (1024**3), 2), 'GB')
"
```

### Step 7: Start the Lyra AI Backend Server
```bash
python backend/app.py
```
The server will bind to `http://0.0.0.0:8000` and automatically allocate all inference, training, Whisper, and LLM tensors to `cuda:0`.

---

## How to Access the Studio on a GPU Machine

### Option A: Local Browser Access
If the GPU machine is your local workstation:
- Open your browser to: `http://localhost:8000`

### Option B: Remote Cloud GPU via SSH Tunnel
If your GPU machine is running on a remote cloud server:
```bash
# Run this on your local laptop / client machine:
ssh -L 8000:localhost:8000 user@<GPU_INSTANCE_IP>
```
Then open `http://localhost:8000` in your local browser.

### Option C: Built-in Zero-Config Public HTTPS Tunnel
Run the included tunnel script on the GPU server:
- Linux: `./share_link.sh`
- Windows: `share_link.bat` or `.\share_link.ps1`

This prints a secure public HTTPS link (e.g. `https://xxxx.loca.lt`) accessible from anywhere.

---

## VS Code Extension Installation (v1.5.1)

The repository provides the pre-compiled extension package: `lyra-ai-1.5.1.vsix` (also in `extension/lyra-ai-1.5.1.vsix`).

### CLI Installation:
```bash
code --install-extension lyra-ai-1.5.1.vsix --force
```

### GUI Installation:
1. Open VS Code.
2. Press `Ctrl+Shift+X` (Extensions view).
3. Click the `...` menu (Views and More Actions) in the top-right corner of the Extensions pane.
4. Select **Install from VSIX...**.
5. Select `lyra-ai-1.5.1.vsix` (or `extension/lyra-ai-1.5.1.vsix`).
6. Open Command Palette (`Ctrl+Shift+P`), type **`Lyra AI: Launch Studio`**, and press Enter.

---

## Project Architecture

```
vs_code_plugin_for_lyra/
|-- backend/
|   |-- app.py                     # Primary REST API (Inference, Training, Speech, LLM, Export)
|   |-- arenesha_engine.py         # Multi-device hardware detection (CUDA, MPS, CPU) & YOLO pipeline
|   |-- export_engine.py           # Edge quantization suite (ONNX, OpenVINO, TorchScript)
|   |-- llm_engine.py              # Local neural LLM engine (TinyLlama, GPT-2, Context ingestion)
|   |-- preflight_engine.py        # Hardware fit profiling & training duration estimator
|   |-- whisper_engine.py          # Offline Whisper speech transcription & SRT/VTT export
|   |-- templates/index.html       # Cyber-glassmorphic unified studio UI
|   |-- requirements-gpu.txt       # CUDA 12.4 PyTorch & GPU dependencies
|   |-- requirements.txt           # Multi-platform CPU fallback requirements
|-- extension/
|   |-- src/
|   |   |-- extension.ts           # Extension entry point & command registration
|   |   |-- webviews/              # Webview panels (Studio, Chat, Training)
|   |   |-- services/              # Chat & backend communication clients
|   |-- lyra-ai-1.4.8.vsix         # Compiled, installable VS Code extension
|   |-- package.json               # Extension manifest (v1.3.4)
|-- setup_gpu.sh                   # 1-Click GPU setup for Ubuntu / Linux
|-- setup_gpu.bat                  # 1-Click GPU setup for Windows
|-- run_backend.sh                 # Backend server launcher for Linux / macOS
|-- run_backend.bat                # Backend server launcher for Windows
|-- DEPLOYMENT_GPU.md              # In-depth GPU troubleshooting & production guide
|-- README.md                      # Primary project documentation
```

---

## Key AI Modules & Capabilities

1. **Inference Studio**:
   - YOLOv8 Object Detection, Segmentation, Pose Estimation, Oriented Bounding Boxes (OBB), and YOLO-World open-vocabulary zero-shot prompt detection.
   - Real-time webcam stream and batch image inspection.

2. **Model Training & Preflight Profiling**:
   - Automated hardware fit analyzer (RAM, VRAM, disk headroom).
   - Training duration estimator with live progression telemetry.

3. **Whisper Speech Studio**:
   - Offline, local speech-to-text audio transcription powered by OpenAI Whisper.
   - Generates full transcripts, timestamped segments, Subtitles (`.SRT`), WebVTT (`.VTT`), and JSON metadata.

4. **LLM Document Reasoning**:
   - Integrated local LLM engine supporting document ingestion (PDF, text, transcript, OCR text) and contextual query generation.

5. **Edge Quantization & Model Optimization Export Suite**:
   - One-click export to **ONNX Runtime**, **TorchScript (C++ LibTorch)**, and **Intel OpenVINO IR**.
   - Automated side-by-side latency benchmarking comparing baseline PyTorch vs exported runtime.
   - Self-contained edge deployment bundles (`.zip`) with zero-dependency standalone runner (`infer_edge.py`).

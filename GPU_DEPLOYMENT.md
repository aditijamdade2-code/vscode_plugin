# Lyra AI GPU API Deployment Guide

Deploy the Lyra AI backend API on an NVIDIA GPU machine and connect it directly from the VS Code extension (`v1.6.4+`) without running a local backend or restarting VS Code.

---

## 1. Ubuntu / Linux GPU Machine (Copy & Paste)

```bash
git clone -b gpu-api https://github.com/arenesha/VsCode_demo.git
cd VsCode_demo/backend
sudo apt-get update && sudo apt-get install -y python3 python3-venv python3-pip libgl1 libglib2.0-0 ffmpeg tesseract-ocr
python3 -m venv .venv
source .venv/bin/activate
pip install --upgrade pip && pip install -r requirements-gpu.txt
python3 -c "import torch; print('CUDA:', torch.cuda.is_available(), torch.cuda.get_device_name(0) if torch.cuda.is_available() else 'none')"
sudo ufw allow 8000/tcp || true
export LYRA_HEADLESS=1
export PORT=8000
export LYRA_API_KEY="lyra_demo_client_100"
python3 app.py
```

---

## 2. Docker on Linux GPU Machine (Copy & Paste)

```bash
git clone -b gpu-api https://github.com/arenesha/VsCode_demo.git
cd VsCode_demo/backend
docker build -f Dockerfile.gpu -t lyra-gpu-api .
docker run -d --name lyra-gpu-api --gpus all -p 8000:8000 -e LYRA_HEADLESS=1 -e LYRA_API_KEY="lyra_demo_client_100" --restart unless-stopped lyra-gpu-api
```

---

## 3. Windows GPU Machine (PowerShell as Administrator)

```powershell
git clone -b gpu-api https://github.com/arenesha/VsCode_demo.git
cd VsCode_demo\backend
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
pip install -r requirements-gpu.txt
New-NetFirewallRule -DisplayName "Lyra AI GPU Port 8000" -Direction Inbound -LocalPort 8000 -Protocol TCP -Action Allow -Profile Any
$env:LYRA_HEADLESS="1"
$env:PORT="8000"
$env:LYRA_API_KEY="lyra_demo_client_100"
python app.py
```

---

## 4. Keep Running in Background (Linux `systemd`)

Create `/etc/systemd/system/lyra-gpu.service`:

```ini
[Unit]
Description=Lyra AI GPU Inference & Training API
After=network.target

[Service]
Type=simple
User=ubuntu
WorkingDirectory=/path/to/VsCode_demo/backend
Environment="LYRA_HEADLESS=1"
Environment="PORT=8000"
Environment="LYRA_API_KEY=lyra_demo_client_100"
ExecStart=/path/to/VsCode_demo/backend/.venv/bin/python app.py
Restart=always
RestartSec=5

[Install]
WantedBy=multi-user.target
```

Enable and start:

```bash
sudo systemctl daemon-reload
sudo systemctl enable --now lyra-gpu
sudo systemctl status lyra-gpu
```

---

## 5. Verify & Connect in VS Code (No Restart Required)

Verify the GPU server from any machine:

```bash
curl http://<GPU_SERVER_IP>:8000/api/health
```

In VS Code (`v1.6.4+`):
1. Open **Lyra AI Studio**.
2. Click **Connect GPU API** in the top bar.
3. Enter:
   - **GPU Server URL**: `http://<GPU_SERVER_IP>:8000`
   - **API Key**: `lyra_demo_client_100` (or your `LYRA_API_KEY`)
4. Click **Connect**. The **Service Status** dot and **GPU Detected** badge update immediately without restarting VS Code.

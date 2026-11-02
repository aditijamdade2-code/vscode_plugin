# Lyra AI — End-to-End YOLOv8-OBB Training & VS Code Extension Platform

A complete, production-ready developer platform connecting **Label Studio (Docker)**, **YOLOv8-OBB (Oriented Bounding Boxes)** GPU/CPU training, live telemetry monitoring, and visual inference inspection directly inside **Visual Studio Code**.

---

## 📁 Project Architecture

```
vs_code_plugin_for_lyra/
├── backend/                               # Lyra AI Engine & Training Platform
│   ├── app/
│   │   ├── core/                          # Compute & GPU Detection (PyTorch CUDA vs CPU)
│   │   ├── services/                      # Dataset Ingestion, YOLOv8-OBB Training, Inference
│   │   ├── static/                        # Synchronized Web Dashboard (HTML/CSS/JS)
│   │   └── main.py                        # FastAPI REST API + Server-Sent Events (SSE)
│   ├── data/
│   │   ├── datasets/                      # Label Studio exports & demo datasets
│   │   ├── runs/obb/                      # 100-Epoch checkpoints & best.pt weights
│   │   └── uploads/                       # Annotated inference outputs
│   └── requirements.txt
│
├── extension/                             # VS Code Extension (Client)
│   ├── src/
│   │   ├── providers/                     # Sidebar TreeViews (Devices, Datasets, Jobs, Models)
│   │   ├── webviews/                      # Training Dashboard & OBB Visualizer
│   │   ├── apiClient.ts                   # Native HTTP API Client
│   │   └── extension.ts                   # Extension Activation
│   ├── resources/icon.svg                 # Activity Bar Branding
│   ├── lyra-ai-1.0.0.vsix                 # Pre-packaged Installable Extension
│   └── package.json
│
├── run_backend.bat                        # 1-Click Launch Script for Backend
└── README.md
```

---

## 🌐 Option 1: Zero-Plugin Live Sharing (Send Them a Link!)

If the other person cannot or does not want to install any `.vsix` plugin files:
1. Double-click **`share_link.bat`** (or in PowerShell run `.\share_link.ps1`).
2. It automatically creates a secure public HTTPS link (e.g. `https://xxxx.loca.lt`) and copies it to your clipboard.
3. Send the link to the other person.
4. **How they open it in their VS Code in 5 seconds:**
   * In their VS Code, press **`Ctrl + Shift + P`**.
   * Type **`Simple Browser: Show`** and press **Enter**.
   * Paste the link!
   * The complete **Lyra AI Platform**, **YOLO Inference Studio**, and **Chatbot** will open and run right inside their VS Code editor tab!

---

## 🚀 Option 2: Running Locally on CPU Right Now

### Step 1: Start the Backend Server
Run the batch file in the root folder, or execute:
```bash
cd backend
python -m uvicorn app.main:app --host 0.0.0.0 --port 8000
```
* **API Documentation**: [http://127.0.0.1:8000/docs](http://127.0.0.1:8000/docs)
* **Web Dashboard**: [http://127.0.0.1:8000/dashboard](http://127.0.0.1:8000/dashboard)

### Step 2: Install the VS Code Plugin
Open a terminal in the root directory and install the pre-built `.vsix`:
```bash
code --install-extension extension/lyra-ai-1.0.0.vsix
```
*(Alternatively, in VS Code: press `Ctrl+Shift+P` ➔ select **Extensions: Install from VSIX...** ➔ choose `extension/lyra-ai-1.0.0.vsix`).*

### Step 3: Use the Extension in VS Code
1. Click the **Lyra AI** icon in the VS Code Activity Bar (left sidebar).
2. Check the **Compute & Execution Engine** view — it confirms connection to `http://127.0.0.1:8000` on **Host CPU**.
3. Under **Dataset & Label Studio**, click **"Generate Demo YOLO-OBB Dataset"** (or select your exported folder from Label Studio).
4. Click **"Open Training Studio (100 Epochs)"**:
   - Set Epochs to **100**.
   - Keep **"Demo Fast Mode"** checked if you want to showcase the 100-epoch progression in 30 seconds for live meetings, or uncheck it for full real compute.
   - Click **"▶ Start 100 Epochs Training"**.
   - Watch live loss curves, mAP50 convergence, and logs stream in real time!
5. Upon reaching Epoch 100, click **"Proceed to Inference Studio"**:
   - Select a test image.
   - Click **"✦ Run OBB Inference"**.
   - View the test image with **oriented (rotated) bounding box polygons** rendered with class labels and confidence percentages!

---

## ⚡ How to Switch from Local CPU to Your E2E GPU Machine

You have an **E2E GPU machine** available. Here is the seamless zero-code procedure to run heavy 100-epoch training on your GPU:

### 1. Run the Backend on the E2E GPU Machine
1. Copy or git clone the `backend/` directory to your E2E GPU instance:
   ```bash
   cd backend
   pip install -r requirements.txt
   ```
2. Start the backend on the GPU instance:
   ```bash
   python -m uvicorn app.main:app --host 0.0.0.0 --port 8000
   ```
   *The backend automatically detects `torch.cuda.is_available() == True`, recognizes your NVIDIA GPU, and switches to `cuda:0`.*

### 2. Connect Your Local VS Code to the E2E GPU
In your local VS Code on your laptop/desktop:
1. Click the **Lyra AI** sidebar ➔ click the plug icon next to **Compute & Execution Engine** (or press `Ctrl+Shift+P` ➔ run `Lyra: Configure Backend Connection`).
2. Enter your E2E GPU machine's IP address:
   ```
   http://<YOUR-E2E-GPU-IP>:8000
   ```
3. **Done!**
   - The status bar at the bottom changes to: `$(zap) Lyra: GPU (NVIDIA ...)`.
   - When you click "Start 100 Epochs Training", the GPU machine executes the full PyTorch CUDA training job.
   - Live loss graphs, epoch progress, and model weights stream back to your local VS Code in real time!

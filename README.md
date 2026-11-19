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

## ⚡ Fastest 1-Click Launch (Run 1 Master Script)

You can launch and manage everything with **1 master script**:

| Operating System | Command / Action |
| :--- | :--- |
| **Windows** | Double-click **`how_to_run.bat`** *(or run `python how_to_run.py`)* |
| **macOS & Linux** | Run **`./how_to_run.sh`** *(or run `python3 how_to_run.py`)* |

**What this 1 script does automatically:**
- Auto-verifies and installs dependencies if missing
- Releases Port 8000 cross-platform
- Optionally installs the VS Code extension
- Starts the Lyra CPU backend engine
- Automatically opens the web studio in your default browser!

---

## 🌐 Option 1: Zero-Plugin Live Sharing (Send Them a Link!)

If the other person cannot or does not want to install any `.vsix` plugin files:
1. Run the share link script:
   * **macOS & Linux**: `./share_link.sh`
   * **Windows**: Double-click `share_link.bat` (or in PowerShell run `.\share_link.ps1`)
2. It automatically creates a secure public HTTPS link (e.g. `https://xxxx.loca.lt`) and copies it to your clipboard.
3. Send the link to the other person.
4. **How they open it in their VS Code in 5 seconds:**
   * In their VS Code, press **`Ctrl + Shift + P`** (or **`Cmd + Shift + P`** on Mac).
   * Type **`Simple Browser: Show`** and press **Enter**.
   * Paste the link!
   * The complete **Lyra AI Platform**, **YOLO Inference Studio**, and **Chatbot** will open and run right inside their VS Code editor tab!

---

## 🚀 Option 2: Running Locally (Windows, macOS & Linux)

### Step 1: Automated Environment Setup
* **macOS & Linux**:
  ```bash
  chmod +x *.sh
  ./setup.sh
  ```
  *(Creates virtualenv, installs Apple Silicon / Intel PyTorch or Linux CPU PyTorch, and sets script permissions)*

* **Windows**:
  ```bash
  python -m venv venv
  venv\Scripts\activate
  pip install -r backend\requirements.txt
  ```

### Step 2: Start the Backend Server
* **macOS & Linux**:
  ```bash
  ./run_backend.sh
  # Or use the universal Python launcher:
  python3 run_app.py
  ```
* **Windows**:
  ```bash
  run_backend.bat
  # Or in PowerShell:
  .\run_backend.ps1
  # Or use the universal Python launcher:
  python run_app.py
  ```
* **Web Dashboard**: [http://127.0.0.1:8000](http://127.0.0.1:8000)

### Step 3: Install the VS Code Plugin
* **macOS & Linux**:
  ```bash
  ./install_plugin.sh
  ```
* **Windows**:
  ```bash
  install_plugin.bat
  ```
*(Alternatively, in VS Code: press `Ctrl+Shift+P` / `Cmd+Shift+P` ➔ select **Extensions: Install from VSIX...** ➔ choose `lyra-ai-1.1.0.vsix`).*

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

## ⚡ Running on Your Ubuntu 22.04 NVIDIA RTX GPU Machine

When cloning this repository to your **Ubuntu 22.04 RTX GPU machine**, follow these 3 simple steps:

### 1. Setup the GPU Environment
```bash
git clone <YOUR-REPO-URL>
cd vs_code_plugin_for_lyra
chmod +x *.sh
./setup_gpu.sh
```
*What this does automatically:*
- Detects your NVIDIA RTX GPU via `nvidia-smi`
- Creates Python virtual environment (`./venv`)
- Installs PyTorch with CUDA 12.4 acceleration (`backend/requirements-gpu.txt`)
- Runs a CUDA verification test displaying your GPU model and VRAM

### 2. Start the GPU Backend Engine
```bash
./run_backend.sh
# (or directly via Python):
python3 run_app.py
```
*The engine boots on `http://0.0.0.0:8000` with full CUDA acceleration active.*

### 3. Connect from Your Client Machine / VS Code
* **Option A: Web Browser**  
  Open `http://<GPU_MACHINE_IP>:8000` from any laptop/browser on the network.
* **Option B: VS Code Extension**  
  In your local VS Code:
  1. Click the **Lyra AI** sidebar -> click the plug icon (or press `Ctrl+Shift+P` -> run `Lyra: Configure Backend Connection`).
  2. Enter: `http://<GPU_MACHINE_IP>:8000` (or your public tunnel URL from `./share_link.sh`).
  3. The status bar immediately updates to:  
     `Lyra: GPU (NVIDIA GeForce RTX ...)`
  4. All inference runs in ~3ms on CUDA, and custom model training runs at maximum GPU throughput!

---

## How to Deliver to End-Users

### Model 1: Remote GPU Host (Recommended for Protecting IP & Model Weights)
1. Keep the backend and `.pt` model weights running on your GPU machine.
2. Send the client only the pre-packaged VS Code extension: `lyra-ai-1.1.0.vsix`.
3. Client installs the VSIX in VS Code:
   - Extensions view (`Ctrl+Shift+X` / `Cmd+Shift+X`) -> `...` menu -> **Install from VSIX...** -> select `lyra-ai-1.1.0.vsix`.
   - Set backend URL via `Ctrl+Shift+P` -> `Lyra: Configure Backend Connection` -> `http://<GPU_IP>:8000` or `https://<TUNNEL_URL>`.

### Model 2: Self-Hosted / Local Run (Client Runs on Their Own Hardware)
1. Send the client the complete zipped package.
2. Client runs:
   - **Windows**: Double-click `install_plugin.bat`, then double-click `how_to_run.bat`.
   - **Linux / macOS**: Run `./install_plugin.sh`, then run `./how_to_run.sh`.
3. Hardware auto-detection automatically selects their local NVIDIA GPU or multi-core CPU.

# Lyra AI Platform — Visual Studio Code Extension

**Lyra AI Platform** connects developers to the Lyra AI ecosystem directly inside Visual Studio Code. This extension features an integrated **AI Chatbot Assistant**, a **YOLOv8-OBB Training Studio** with real-time metrics, a **Dataset Connector for Label Studio**, and an interactive **Oriented Bounding Box Visualizer**.

---

## Key Features

### 1. Lyra AI Chatbot Assistant
- **Interactive Chat Panel**: Accessible directly in the sidebar or as an editor tab.
- **Explain Selected Code**: Right-click any selected code to receive immediate explanations (with an explicit security confirmation before transmission).
- **Computer Vision & Platform Guidance**: Ask questions regarding YOLOv8-OBB annotations, Label Studio export structures, training configurations, and platform commands.
- **Local Demo Sandbox**: Cleanly identified local demo mode for safe offline evaluation before production chatbot connection.

### 2. YOLOv8-OBB Training Studio
- **100-Epoch Training**: Launch training on CPU with live loss and mAP50 convergence charts.
- **Real-Time Telemetry**: Box loss, classification loss, distribution focal loss, precision, recall, and stdout streaming.
- **Model Checkpoints**: Automatic saving and registration of `best.pt` weights.

### 3. Oriented Bounding Box (OBB) Visualizer
- **Rotated Polygon Rendering**: Visual inspection of 4-corner polygon bounding boxes (`x1 y1 x2 y2 x3 y4`).
- **Interactive Inspection**: Confidence sliders, IoU tuning, and detection coordinate breakdowns.

### 4. Label Studio Integration
- **Dataset Validation**: 1-click verification of `data.yaml`, image directories, and label files exported from Label Studio.
- **Demo Dataset Generator**: Generate sample rotated polygon datasets instantly for testing.

---

## Getting Started

### 1. Open the Chatbot Assistant
- Click the **Lyra AI Platform** icon in the VS Code Activity Bar (left sidebar).
- Type a message in the chat input and press `Enter` to chat.
- Press `Shift + Enter` to insert a new line.

### 2. Explain Code
1. Open any source file in VS Code.
2. Highlight a code snippet.
3. Right-click and select **"Lyra: Explain Selected Code"** (or press `Ctrl + Shift + P` and run the command).
4. Confirm the prompt to view the detailed explanation.

### 3. Launch Training
1. In the sidebar, click **"Open Training Studio (100 Epochs)"**.
2. Click **"▶ Start 100 Epochs Training"**.
3. When training finishes, click **"Proceed to Inference Studio"** to test the model!

---

## Security & Privacy
- **Zero Hardcoded Secrets**: No API keys, credentials, or cloud secrets are baked into the extension.
- **Safe Webview Communication**: Strictly uses VS Code's internal message protocol (`postMessage`).
- **User Confirmation**: Source code is never sent without explicit user confirmation.
- **No Command Execution**: Does not execute unapproved terminal commands.

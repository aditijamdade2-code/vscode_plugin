# Change Log

All notable changes to the **Lyra AI Platform** extension will be documented in this file.

## [1.0.0] - Initial Functional Demo Release

### Added
- **Lyra AI Chatbot Panel**: Interactive conversational assistant with Markdown support, code explanation, and local demo intelligence.
- **YOLOv8-OBB Training Studio**: Real-time convergence tracking, loss & mAP50 live graphs, and training telemetry.
- **Oriented Bounding Box (OBB) Visualizer**: Interactive canvas rendering rotated bounding boxes, confidence chips, and polygon coordinates.
- **Label Studio Ingestion**: 1-click dataset validation and synthetic demo OBB dataset generator.
- **Commands**:
  - `Lyra: Open Lyra AI Platform`
  - `Lyra: Start a New Chat`
  - `Lyra: Clear Conversation`
  - `Lyra: Explain Selected Code` (with security confirmation)
  - `Lyra: Open Live Training Dashboard`
  - `Lyra: Open OBB Inference Visualizer`
  - `Lyra: Generate Demo YOLOv8-OBB Dataset`
  - `Lyra: Validate Label Studio Export Directory`
  - `Lyra: Open Web Dashboard in Browser`
- **Security & Privacy**:
  - Zero hardcoded credentials or API keys.
  - Safe message validation between Webview and extension host.
  - Explicit user confirmation before analyzing selected code.
  - Offline local demo mode sandbox.

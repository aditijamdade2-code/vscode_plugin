# Change Log

All notable changes to the **Lyra AI Platform** extension will be documented in this file.

## [1.2.0] - Whisper Speech-to-Text & Subtitles Studio

### Added
- **Whisper Speech Studio**: Complete offline neural speech recognition and translation powered by OpenAI Whisper (`tiny` and `base` models).
- **Multi-Modal Audio Ingestion**: Audio file upload (WAV, MP3, M4A, FLAC, OGG), preloaded benchmark audio samples, and live browser/webview microphone recording.
- **Timestamped Transcription & Subtitle Generation**: Real-time sentence segment cards with clickable timestamp seeks, SubRip Subtitles (`.srt`), WebVTT (`.vtt`), and structured JSON metadata exports.
- **Hardware Auto-Detection**: Seamless compute routing between multi-core CPU and NVIDIA CUDA GPU.
- **New VS Code Command**: `Lyra: Open Whisper Speech Studio` (`lyra.openWhisperStudio`).

## [1.1.0] - YOLO Vision Suite & Table OCR Studio

### Added
- **Full YOLO Vision Suite**: Support for Detect, Instance Segmentation, Pose Estimation, Oriented Bounding Boxes (OBB), and YOLO-World Open-Vocabulary Zero-Shot detection.
- **Table OCR & Extraction Studio**: Offline document OCR, morphological table grid detection, cell extraction, and CSV/JSON/Markdown exports.
- **Organized Model Groups**: Dropdowns separated into Official Built-in AI Models and Trained/Custom Models across Inference and Training studios.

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

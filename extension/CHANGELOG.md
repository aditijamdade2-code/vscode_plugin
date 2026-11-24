# Change Log

All notable changes to the **Lyra AI Platform** extension will be documented in this file.

## [1.3.1] - Dedicated LLM Reasoning Studio Tab

### Added
- **LLM Reasoning Studio (Tab 6)**: Added a dedicated interactive LLM Reasoning & Code Intelligence Studio tab directly into the Lyra AI Studio navigation bar.
- **Unified 6-Tab Studio Navigation**: Seamlessly navigate between `Inference Studio`, `Live Webcam`, `Model Training`, `Table OCR Studio`, `Whisper Speech Studio`, and `LLM Reasoning Studio`.
- **Model & LoRA Configuration**: Interactive selection between `TinyLlama 1.1B Chat` (deep reasoning) and `GPT-2 Fast` (ultra-low latency), with auto-detection of local LoRA PEFT adapters.
- **Inference Telemetry HUD**: Real-time generation performance display featuring Tokens Generated, Tokens/Sec generation speed, Total Latency in milliseconds, and Compute Hardware Accelerator details.
- **Task Presets**: Instant one-click presets for YOLOv8 architecture bottlenecks, PyTorch DataLoader optimization on Windows, edge ONNX/OpenVINO INT8 quantization, and code reviews.
- **Multi-View Reasoning Inspection**: Switch between Formatted Markdown Reasoning, Multi-Turn Conversation History, and Raw JSON debug telemetry.
- **Code Attachment & Export**: Attach Python/C++ code snippets for explanation, with 1-click code block copying, response clipboard copy, and `.md` / `.json` downloads.
- **New Command**: `Lyra: Open LLM Reasoning Studio` (`lyra.openLlmStudio`).

## [1.3.0] - Local LLM Engine (TinyLlama-1.1B-Chat & GPT-2)

### Added
- **Local Neural LLM Engine**: Integrated offline text and code intelligence powered by `TinyLlama-1.1B-Chat` (1.1B parameters) and `GPT-2` (124M parameters).
- **LoRA Adapter Support**: Integrated PEFT (`peft`) adapter loading pipeline for parameter-efficient fine-tuning.
- **Upgraded Lyra AI Chatbot**: Conversational assistant powered by local neural models instead of static responses, with multi-turn chat templates and live hardware device routing (CPU / CUDA / MPS).
- **Code Reasoning & Explanation**: Context-aware code explanation for Python, TypeScript, and YOLO vision workflows.
- **Model Selector**: Switch directly between `TinyLlama 1.1B` (deep reasoning) and `GPT-2 Fast` (low latency).
- **Multi-Modal Quick Action Chips**: 1-click prompts for Whisper Speech, YOLO Vision, Table OCR, and Code Explanation.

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

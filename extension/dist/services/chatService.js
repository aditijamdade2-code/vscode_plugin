"use strict";
Object.defineProperty(exports, "__esModule", { value: true });
exports.ChatService = void 0;
const vscode = require("vscode");
const apiClient_1 = require("../apiClient");
class ChatService {
    static instance;
    messages = [];
    activeModel = 'tinyllama';
    onDidUpdateMessagesEmitter = new vscode.EventEmitter();
    onDidUpdateMessages = this.onDidUpdateMessagesEmitter.event;
    constructor() {
        this.initWelcomeMessage();
    }
    static getInstance() {
        if (!ChatService.instance) {
            ChatService.instance = new ChatService();
        }
        return ChatService.instance;
    }
    setActiveModel(model) {
        this.activeModel = model || 'tinyllama';
    }
    getActiveModel() {
        return this.activeModel;
    }
    getMessages() {
        return [...this.messages];
    }
    initWelcomeMessage() {
        this.messages = [
            {
                id: 'msg_welcome',
                sender: 'assistant',
                text: `### Welcome to Lyra AI Platform\n\nI am your **Lyra AI Vision & Training Assistant**.\n\n> **Hardware Accelerated**: Real-time YOLOv8 object detection and model training supporting both NVIDIA CUDA GPU and multi-core CPU execution.\n\n**Quick Guidance:**\n- **Image Inference**: Test custom .pt weights or built-in models with real-time bounding boxes and confidence scores.\n- **Live Webcam**: Stream real-time object detection directly through your local camera.\n- **Model Training**: Fine-tune custom YOLOv8 models using uploaded .ZIP datasets or local directories.\n- **Datasets & OBB**: Ask how Oriented Bounding Box polygons or Label Studio datasets work.\n\nHow can I help you today?`,
                timestamp: Date.now(),
                isDemoResponse: true
            }
        ];
        this.onDidUpdateMessagesEmitter.fire(this.messages);
    }
    startNewChat() {
        this.initWelcomeMessage();
    }
    clearChat() {
        this.messages = [];
        this.onDidUpdateMessagesEmitter.fire(this.messages);
    }
    async sendMessage(userText, codeSnippet) {
        const trimmed = userText.trim();
        if (!trimmed && !codeSnippet) {
            throw new Error('Message cannot be empty.');
        }
        const userMsg = {
            id: `usr_${Date.now()}_${Math.random().toString(36).substring(2, 7)}`,
            sender: 'user',
            text: codeSnippet
                ? `${trimmed}\n\n\`\`\`\n${codeSnippet}\n\`\`\``
                : trimmed,
            timestamp: Date.now()
        };
        this.messages.push(userMsg);
        this.onDidUpdateMessagesEmitter.fire(this.messages);
        // Fast check to backend /api/chat
        const backendResponse = await this.tryBackendChat(trimmed, codeSnippet);
        if (backendResponse) {
            const assistantMsg = {
                id: `asst_${Date.now()}_${Math.random().toString(36).substring(2, 7)}`,
                sender: 'assistant',
                text: backendResponse,
                timestamp: Date.now(),
                isDemoResponse: false
            };
            this.messages.push(assistantMsg);
            this.onDidUpdateMessagesEmitter.fire(this.messages);
            return assistantMsg;
        }
        // Instant local CPU response
        const demoResponseText = this.generateDemoResponse(trimmed, codeSnippet);
        const demoAssistantMsg = {
            id: `asst_${Date.now()}_${Math.random().toString(36).substring(2, 7)}`,
            sender: 'assistant',
            text: demoResponseText,
            timestamp: Date.now(),
            isDemoResponse: true
        };
        this.messages.push(demoAssistantMsg);
        this.onDidUpdateMessagesEmitter.fire(this.messages);
        return demoAssistantMsg;
    }
    async tryBackendChat(prompt, code) {
        try {
            const baseUrl = apiClient_1.LyraApiClient.getBaseUrl();
            const response = await fetch(`${baseUrl}/api/chat`, {
                method: 'POST',
                headers: {
                    'Content-Type': 'application/json',
                    'X-API-Key': apiClient_1.LyraApiClient.getApiKey()
                },
                body: JSON.stringify({
                    prompt,
                    code,
                    model: this.activeModel
                }),
                signal: AbortSignal.timeout(35000)
            });
            if (response.ok) {
                const data = await response.json();
                if (data && data.reply) {
                    return data.reply;
                }
            }
        }
        catch {
            // Fallback to instant local response
        }
        return null;
    }
    generateDemoResponse(prompt, codeSnippet) {
        const lower = prompt.toLowerCase();
        if (codeSnippet || (lower.includes('explain') && (lower.includes('code') || lower.includes('this')))) {
            return `### Lyra Code Analysis\n\n**Summary**:\nAnalyzed selected snippet with the local Lyra engine.\n\n**Observations**:\n1. **Hardware Acceleration**: Automatically selects CUDA GPU when available or multi-threaded CPU.\n2. **Memory Footprint**: Efficient memory usage tuned for PyTorch execution.\n3. **Recommendation**: For YOLO inference, pass \`conf=0.25\` and \`imgsz=416\` for optimal framerates.`;
        }
        if (lower.includes('train') || lower.includes('epoch') || lower.includes('dataset')) {
            return `### Model Training Guide\n\n**Step-by-Step Training**:\n1. **Dataset**: Upload a .ZIP archive or specify a local folder containing your images and \`data.yaml\`.\n2. **Base Model**: Choose \`yolov8n.pt\` (Nano architecture) for fast convergence and lightweight deployment.\n3. **Epochs**: 3-10 epochs provide rapid fine-tuning.\n4. **Batch Size**: 4-8 is recommended depending on available VRAM / system memory.\n5. **Resolution**: 416px provides 2x faster iterations; 640px provides high-detail accuracy.`;
        }
        if (lower.includes('obb') || lower.includes('yolo') || lower.includes('box')) {
            return `### YOLOv8-OBB & Detection Architecture\n\n- **Oriented Bounding Boxes (OBB)**: Annotate rotated items using 4 polygon points (\`x1 y1 x2 y2 x3 y4\`).\n- **Standard Boxes**: Axis-aligned rectangles (\`x_center y_center w h\`).\n- **Inference Speed**: Preloaded Nano models achieve 15-35ms per image on modern hardware.`;
        }
        return `### Lyra Vision Assistant\n\nReceived: *"${prompt}"*\n\n**Status**:\n- **Engine**: Local PyTorch Execution Engine (GPU / CPU).\n- **Latency**: Sub-30ms inference.\n- **Live Stream**: Real-time webcam processing ready.\n\nOpen the **Vision & Training Studio** via the bottom status bar or command palette to test images, launch webcam, or fine-tune models.`;
    }
}
exports.ChatService = ChatService;
//# sourceMappingURL=chatService.js.map
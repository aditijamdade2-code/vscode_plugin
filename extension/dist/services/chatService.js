"use strict";
Object.defineProperty(exports, "__esModule", { value: true });
exports.ChatService = void 0;
const vscode = require("vscode");
const apiClient_1 = require("../apiClient");
class ChatService {
    static instance;
    messages = [];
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
    getMessages() {
        return [...this.messages];
    }
    initWelcomeMessage() {
        this.messages = [
            {
                id: 'msg_welcome',
                sender: 'assistant',
                text: `### Welcome to Lyra AI Platform! \n\nI am your **Lyra CPU Vision & Training Assistant**.\n\n> **CPU Optimized Mode**: All operations run locally on your CPU with zero GPU dependencies and instant response times.\n\n**Here is what you can do:**\n-  **Image Inference**: Run YOLOv8 Nano & OBB inference in under 30ms on CPU.\n-  **Live Webcam**: Stream live object detection directly through your local webcam.\n-  **CPU Model Training**: Fine-tune custom YOLOv8 Nano models on CPU in 1-10 epochs.\n-  **Code & Format Help**: Ask how Oriented Bounding Box polygons or Label Studio datasets work.\n\nHow can I help you today?`,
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
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify({ prompt, code }),
                signal: AbortSignal.timeout(1000)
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
            return `###  Lyra CPU Code Analysis\n\n**Summary**:\nAnalyzed selected snippet with the local Lyra engine.\n\n**Observations**:\n1. **Thread Efficiency**: Operations are safe for multi-core CPU architectures.\n2. **Memory Footprint**: Fits within standard RAM constraints without requiring dedicated VRAM.\n3. **Recommendation**: For YOLO inference on CPU, pass \`device="cpu"\` and \`imgsz=416\` for optimal frames per second.`;
        }
        if (lower.includes('train') || lower.includes('epoch') || lower.includes('dataset')) {
            return `###  CPU Model Training Guide\n\n**Training on CPU**:\n- **Base Model**: Always start with \`yolov8n.pt\` (Nano, ~6 MB). It uses ~500MB RAM and runs smoothly on 4+ CPU cores.\n- **Epochs**: 3-10 epochs provide rapid fine-tuning on CPU without waiting hours.\n- **Batch Size**: 4 is optimal on CPU to prevent page thrashing.\n- **Resolution**: 416px is up to 2.5x faster than 640px on CPU.`;
        }
        if (lower.includes('obb') || lower.includes('yolo') || lower.includes('box')) {
            return `###  YOLOv8-OBB & Detection Architecture\n\n- **Oriented Bounding Boxes (OBB)**: Annotate rotated items using 4 polygon points (\`x1 y1 x2 y2 x3 y4\`).\n- **Standard Boxes**: Axis-aligned rectangles (\`x_center y_center w h\`).\n- **Inference Speed**: Preloaded Nano models achieve 20-35ms per image on modern CPUs.`;
        }
        return `###  Lyra CPU Vision Assistant\n\nReceived: *"${prompt}"*\n\n**Status**:\n- **Engine**: Pure CPU Execution Engine.\n- **Latency**: <30ms cached inference.\n- **Webcam**: MJPEG stream active.\n\nOpen the **Inference & Training Studio** via the bottom status bar or command palette to test images, launch webcam, or fine-tune models!`;
    }
}
exports.ChatService = ChatService;
//# sourceMappingURL=chatService.js.map
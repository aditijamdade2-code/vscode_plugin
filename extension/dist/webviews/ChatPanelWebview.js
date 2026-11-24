"use strict";
Object.defineProperty(exports, "__esModule", { value: true });
exports.ChatPanelWebview = void 0;
const vscode = require("vscode");
const chatService_1 = require("../services/chatService");
class ChatPanelWebview {
    _extensionUri;
    static viewType = 'lyra-chat';
    _view;
    _chatService = chatService_1.ChatService.getInstance();
    _disposables = [];
    constructor(_extensionUri) {
        this._extensionUri = _extensionUri;
        this._chatService.onDidUpdateMessages((messages) => {
            this.sendMessagesToWebview(messages);
        });
    }
    resolveWebviewView(webviewView, context, _token) {
        this._view = webviewView;
        webviewView.webview.options = {
            enableScripts: true,
            localResourceRoots: [this._extensionUri]
        };
        webviewView.webview.html = this._getHtmlForWebview();
        webviewView.webview.onDidReceiveMessage(async (data) => {
            if (!data || typeof data !== 'object') {
                return;
            }
            switch (data.command) {
                case 'sendMessage':
                    if (typeof data.text === 'string' && data.text.trim()) {
                        try {
                            this._view?.webview.postMessage({ command: 'setLoading', loading: true });
                            await this._chatService.sendMessage(data.text);
                        }
                        catch (err) {
                            this._view?.webview.postMessage({ command: 'showError', error: err.message || 'Failed to process message' });
                        }
                        finally {
                            this._view?.webview.postMessage({ command: 'setLoading', loading: false });
                        }
                    }
                    break;
                case 'newChat':
                    this._chatService.startNewChat();
                    break;
                case 'clearChat':
                    const confirm = await vscode.window.showWarningMessage('Are you sure you want to clear the conversation?', { modal: true }, 'Clear Conversation');
                    if (confirm === 'Clear Conversation') {
                        this._chatService.clearChat();
                    }
                    break;
                case 'requestInitialMessages':
                    this.sendMessagesToWebview(this._chatService.getMessages());
                    break;
                case 'setModel':
                    if (data.model) {
                        this._chatService.setActiveModel(data.model);
                    }
                    break;
                case 'explainSelectedCode':
                    vscode.commands.executeCommand('lyra.explainCode');
                    break;
                case 'openVisionWorkshop':
                    vscode.commands.executeCommand('lyra.openInferenceStudio');
                    break;
            }
        }, null, this._disposables);
    }
    sendMessagesToWebview(messages) {
        this._view?.webview.postMessage({
            command: 'updateMessages',
            messages: messages
        });
    }
    focus() {
        this._view?.show?.(true);
    }
    _getHtmlForWebview() {
        return `<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8">
  <meta name="viewport" content="width=device-width, initial-scale=1.0">
  <title>Lyra AI Assistant</title>
  <link rel="preconnect" href="https://fonts.googleapis.com" />
  <link rel="preconnect" href="https://fonts.gstatic.com" crossorigin />
  <link href="https://fonts.googleapis.com/css2?family=JetBrains+Mono:wght@400;500;600&family=Urbanist:wght@400;500;600;700;800&display=swap" rel="stylesheet" />

  <style>
    :root {
      --bg: #0A0D1D;
      --bg-gradient: radial-gradient(circle at 10% 10%, #161D3E 0%, #0C1024 45%, #070914 100%);
      --fg: #E2E8F0;
      --card-bg: rgba(18, 23, 50, 0.82);
      --border: rgba(95, 185, 221, 0.18);
      --input-bg: #080B1A;
      --input-fg: #FFFFFF;
      --primary: #06B6D4;
      --primary-light: #5FB9DD;
      --user-bubble: #0F2448;
      --user-border: rgba(6, 182, 212, 0.4);
      --asst-bubble: rgba(14, 19, 44, 0.88);
      --asst-border: rgba(95, 185, 221, 0.18);
      --tag-demo: #F59E0B;
      --btn-gradient: linear-gradient(135deg, #06B6D4 0%, #2563EB 100%);
      --font-family: 'Urbanist', -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif;
      --font-mono: 'JetBrains Mono', Consolas, monospace;
    }
    * { box-sizing: border-box; margin: 0; padding: 0; }
    body {
      background: var(--bg);
      background-image: var(--bg-gradient);
      color: var(--fg);
      font-family: var(--font-family);
      font-size: 13px;
      display: flex;
      flex-direction: column;
      height: 100vh;
      overflow: hidden;
    }

    /* Header Bar */
    .chat-header {
      padding: 10px 14px;
      border-bottom: 1px solid var(--border);
      display: flex;
      justify-content: space-between;
      align-items: center;
      background: var(--card-bg);
      backdrop-filter: blur(10px);
      flex-shrink: 0;
    }
    .header-title {
      font-weight: 800;
      font-size: 13px;
      display: flex;
      align-items: center;
      gap: 6px;
      color: #FFFFFF;
      letter-spacing: -0.01em;
    }
    .header-actions {
      display: flex;
      gap: 6px;
    }
    .btn-icon {
      background: rgba(95, 185, 221, 0.1);
      border: 1px solid var(--border);
      color: var(--primary-light);
      padding: 3px 8px;
      border-radius: 5px;
      font-size: 11px;
      font-weight: 700;
      cursor: pointer;
      transition: all 0.2s ease;
      font-family: inherit;
    }
    .btn-icon:hover {
      background: rgba(6, 182, 212, 0.25);
      border-color: var(--primary);
      color: #FFFFFF;
    }

    /* Banner for Studio launcher */
    .studio-banner {
      padding: 8px 12px;
      background: rgba(6, 182, 212, 0.08);
      border-bottom: 1px solid var(--border);
      flex-shrink: 0;
    }
    .btn-studio {
      width: 100%;
      background: linear-gradient(135deg, rgba(6, 182, 212, 0.25) 0%, rgba(37, 99, 235, 0.2) 100%);
      border: 1px solid var(--primary);
      color: #FFFFFF;
      padding: 7px 10px;
      border-radius: 6px;
      font-weight: 750;
      cursor: pointer;
      display: flex;
      align-items: center;
      justify-content: center;
      gap: 6px;
      font-size: 12px;
      box-shadow: 0 2px 10px rgba(6, 182, 212, 0.2);
      transition: all 0.2s ease;
      font-family: inherit;
    }
    .btn-studio:hover {
      background: linear-gradient(135deg, #06B6D4 0%, #2563EB 100%);
      box-shadow: 0 4px 16px rgba(6, 182, 212, 0.4);
      transform: translateY(-1px);
    }

    /* Message History */
    .chat-messages {
      flex: 1;
      padding: 12px;
      overflow-y: auto;
      display: flex;
      flex-direction: column;
      gap: 10px;
    }
    .msg-row {
      display: flex;
      flex-direction: column;
      max-width: 95%;
    }
    .msg-user {
      align-self: flex-end;
    }
    .msg-asst {
      align-self: flex-start;
    }
    .msg-sender {
      font-size: 11px;
      color: #8E9BB5;
      margin-bottom: 3px;
      display: flex;
      align-items: center;
      gap: 6px;
      font-weight: 600;
    }
    .badge-demo {
      background: rgba(245, 158, 11, 0.15);
      color: var(--tag-demo);
      border: 1px solid rgba(245, 158, 11, 0.35);
      padding: 1px 5px;
      border-radius: 999px;
      font-size: 9px;
      font-weight: 700;
    }
    .msg-bubble {
      padding: 9px 12px;
      border-radius: 8px;
      line-height: 1.5;
      word-break: break-word;
      border: 1px solid var(--border);
      font-size: 12.5px;
    }
    .msg-user .msg-bubble {
      background: var(--user-bubble);
      color: #FFFFFF;
      border-color: var(--user-border);
      box-shadow: 0 2px 10px rgba(6, 182, 212, 0.15);
    }
    .msg-asst .msg-bubble {
      background: var(--asst-bubble);
      color: var(--fg);
      border-color: var(--asst-border);
    }

    /* Markdown Styling */
    .msg-bubble h1, .msg-bubble h2, .msg-bubble h3 {
      font-size: 13.5px;
      margin: 6px 0 3px 0;
      color: #FFFFFF;
      font-weight: 700;
    }
    .msg-bubble p { margin-bottom: 6px; }
    .msg-bubble p:last-child { margin-bottom: 0; }
    .msg-bubble ul, .msg-bubble ol {
      margin: 4px 0 6px 16px;
    }
    .msg-bubble li { margin-bottom: 2px; }
    .msg-bubble blockquote {
      border-left: 3px solid var(--primary);
      padding: 3px 8px;
      margin: 6px 0;
      background: rgba(6, 182, 212, 0.1);
      font-size: 12px;
      border-radius: 0 4px 4px 0;
    }
    .msg-bubble code {
      background: rgba(255, 255, 255, 0.1);
      padding: 2px 5px;
      border-radius: 4px;
      font-family: var(--font-mono);
      font-size: 11.5px;
      color: #79D6F4;
    }
    .msg-bubble pre {
      background: #04060E;
      padding: 8px;
      border-radius: 6px;
      overflow-x: auto;
      margin: 6px 0;
      border: 1px solid var(--border);
    }
    .msg-bubble pre code {
      background: transparent;
      padding: 0;
      color: #94A3B8;
    }

    /* Loading Spinner */
    .typing-indicator {
      display: none;
      align-self: flex-start;
      padding: 6px 10px;
      background: var(--asst-bubble);
      border: 1px solid var(--border);
      border-radius: 8px;
      font-size: 11.5px;
      color: #8E9BB5;
      align-items: center;
      gap: 6px;
      margin: 0 12px 6px 12px;
    }
    .spinner {
      width: 10px;
      height: 10px;
      border: 2px solid var(--border);
      border-top-color: var(--primary);
      border-radius: 50%;
      animation: spin 0.8s linear infinite;
    }
    @keyframes spin { to { transform: rotate(360deg); } }

    /* Error Banner */
    .error-banner {
      display: none;
      background: rgba(239, 68, 68, 0.15);
      border: 1px solid rgba(239, 68, 68, 0.4);
      color: #F87171;
      padding: 6px 10px;
      font-size: 11.5px;
      margin: 0 12px 6px 12px;
      border-radius: 5px;
    }

    /* Quick Action Chips */
    .quick-chips {
      padding: 0 12px 6px 12px;
      display: flex;
      flex-wrap: wrap;
      gap: 5px;
      flex-shrink: 0;
    }
    .chip {
      background: rgba(6, 182, 212, 0.08);
      border: 1px solid rgba(6, 182, 212, 0.25);
      color: var(--primary-light);
      padding: 3px 8px;
      border-radius: 12px;
      font-size: 11px;
      font-weight: 600;
      cursor: pointer;
      transition: all 0.2s ease;
    }
    .chip:hover {
      background: rgba(6, 182, 212, 0.2);
      border-color: var(--primary);
      color: #FFFFFF;
      transform: translateY(-1px);
    }

    /* Input Footer */
    .chat-footer {
      padding: 10px 12px;
      border-top: 1px solid var(--border);
      background: var(--card-bg);
      backdrop-filter: blur(10px);
      display: flex;
      flex-direction: column;
      gap: 6px;
      flex-shrink: 0;
    }
    .input-box-wrapper {
      display: flex;
      gap: 6px;
      align-items: flex-end;
    }
    textarea {
      flex: 1;
      background: var(--input-bg);
      color: var(--input-fg);
      border: 1px solid var(--border);
      border-radius: 6px;
      padding: 8px 10px;
      font-family: inherit;
      font-size: 12.5px;
      resize: none;
      min-height: 38px;
      max-height: 100px;
      line-height: 1.4;
      transition: border 0.2s ease;
    }
    textarea:focus {
      outline: none;
      border-color: var(--primary);
      box-shadow: 0 0 8px rgba(6, 182, 212, 0.2);
    }
    .btn-send {
      background: var(--btn-gradient);
      color: #FFFFFF;
      border: none;
      padding: 8px 12px;
      border-radius: 6px;
      font-weight: 750;
      cursor: pointer;
      font-size: 12.5px;
      height: 38px;
      box-shadow: 0 2px 10px rgba(6, 182, 212, 0.3);
      transition: all 0.2s ease;
      font-family: inherit;
    }
    .btn-send:hover {
      filter: brightness(1.1);
      box-shadow: 0 4px 14px rgba(6, 182, 212, 0.45);
    }
    .footer-hints {
      font-size: 10.5px;
      color: #8E9BB5;
      display: flex;
      justify-content: space-between;
    }
  </style>
</head>
<body>
  <div class="chat-header">
    <div class="header-title">
      <span>LYRA AI ASSISTANT</span>
    </div>
    <div style="display:flex; align-items:center; gap:6px;">
      <select id="chatModelSelect" onchange="onModelChange(event)" style="background:rgba(10,14,32,0.8); border:1px solid rgba(95,185,221,0.25); border-radius:4px; color:#38BDF8; font-size:10px; padding:2px 5px; outline:none; font-family:inherit; cursor:pointer;">
        <option value="tinyllama" selected>TinyLlama 1.1B</option>
        <option value="gpt2">GPT-2 Fast</option>
      </select>
      <div class="header-actions">
        <button class="btn-icon" onclick="triggerNewChat()" title="Start New Conversation">New</button>
        <button class="btn-icon" onclick="triggerClearChat()" title="Clear Messages">Clear</button>
      </div>
    </div>
  </div>

  <div class="studio-banner">
    <button class="btn-studio" onclick="openWorkshopAction()">
      Open AI Vision & Training Studio
    </button>
  </div>

  <div class="chat-messages" id="messagesContainer">
    <!-- Messages dynamically rendered here -->
  </div>

  <div class="typing-indicator" id="typingIndicator">
    <div class="spinner"></div>
    <span>Lyra AI is processing...</span>
  </div>

  <div class="error-banner" id="errorBanner"></div>

  <div class="quick-chips">
    <div class="chip" onclick="explainCodeAction()">Explain Code</div>
    <div class="chip" onclick="sendQuickPrompt('How do I run Whisper speech transcription offline in Lyra?')">Whisper Audio</div>
    <div class="chip" onclick="sendQuickPrompt('How do YOLOv8-OBB and segmentation models work?')">YOLO Vision</div>
    <div class="chip" onclick="sendQuickPrompt('How does Table OCR detect and clean document matrices?')">Table OCR</div>
  </div>

  <div class="chat-footer">
    <div class="input-box-wrapper">
      <textarea id="messageInput" placeholder="Ask Lyra AI anything..." rows="1"></textarea>
      <button class="btn-send" id="sendBtn" onclick="handleSend()">Send</button>
    </div>
    <div class="footer-hints">
      <span>Enter: Send | Shift+Enter: New line</span>
      <span style="color: var(--primary-light);">Hardware Accelerated</span>
    </div>
  </div>

  <script>
    const vscode = acquireVsCodeApi();
    const container = document.getElementById('messagesContainer');
    const input = document.getElementById('messageInput');
    const typingIndicator = document.getElementById('typingIndicator');
    const errorBanner = document.getElementById('errorBanner');

    // Auto-expand textarea
    input.addEventListener('input', function() {
      this.style.height = 'auto';
      this.style.height = Math.min(this.scrollHeight, 100) + 'px';
    });

    // Enter to send, Shift+Enter for newline
    input.addEventListener('keydown', function(e) {
      if (e.key === 'Enter' && !e.shiftKey) {
        e.preventDefault();
        handleSend();
      }
    });

    function handleSend() {
      const text = input.value.trim();
      if (!text) return;

      errorBanner.style.display = 'none';
      input.value = '';
      input.style.height = 'auto';

      vscode.postMessage({
        command: 'sendMessage',
        text: text
      });
    }

    function triggerNewChat() {
      vscode.postMessage({ command: 'newChat' });
    }

    function triggerClearChat() {
      vscode.postMessage({ command: 'clearChat' });
    }

    function onModelChange(event) {
      const model = event.target.value;
      vscode.postMessage({ command: 'setModel', model: model });
    }

    function explainCodeAction() {
      vscode.postMessage({ command: 'explainSelectedCode' });
    }

    function sendQuickPrompt(promptText) {
      vscode.postMessage({
        command: 'sendMessage',
        text: promptText
      });
    }

    // Markdown Parser (Lightweight, Safe)
    function parseMarkdown(md) {
      if (!md) return '';
      const b = String.fromCharCode(96);
      const codeBlockRegex = new RegExp(b + b + b + '([\\s\\S]*?)' + b + b + b, 'gm');
      const inlineCodeRegex = new RegExp(b + '([^' + b + ']+)' + b, 'gm');

      let html = md
        .replace(/&/g, '&amp;')
        .replace(/</g, '&lt;')
        .replace(/>/g, '&gt;')
        .replace(/^### (.*$)/gim, '<h3>$1</h3>')
        .replace(/^## (.*$)/gim, '<h2>$1</h2>')
        .replace(/^# (.*$)/gim, '<h1>$1</h1>');

      html = html.replace(codeBlockRegex, '<pre><code>$1</code></pre>');
      html = html.replace(inlineCodeRegex, '<code>$1</code>');

      html = html
        .replace(/\\*\\*(.*?)\\*\\*/gm, '<strong>$1</strong>')
        .replace(/\\*(.*?)\\*/gm, '<em>$1</em>')
        .replace(/^\\&gt; (.*$)/gim, '<blockquote>$1</blockquote>')
        .replace(/^\\s*-\\s+(.*$)/gim, '<li>$1</li>')
        .replace(/\\n/gim, '<br>');

      html = html.replace(/(<li>.*?<\\/li>)/gs, '<ul>$1</ul>');
      return html;
    }

    // Handle messages from Extension Host
    window.addEventListener('message', event => {
      const msg = event.data;
      switch (msg.command) {
        case 'updateMessages':
          renderMessages(msg.messages || []);
          break;

        case 'setLoading':
          typingIndicator.style.display = msg.loading ? 'flex' : 'none';
          if (msg.loading) {
            container.scrollTop = container.scrollHeight;
          }
          break;

        case 'showError':
          errorBanner.innerText = msg.error || 'An error occurred';
          errorBanner.style.display = 'block';
          break;
      }
    });

    function renderMessages(messages) {
      container.innerHTML = '';
      messages.forEach(m => {
        const isUser = m.sender === 'user';
        const row = document.createElement('div');
        row.className = 'msg-row ' + (isUser ? 'msg-user' : 'msg-asst');

        const senderLabel = document.createElement('div');
        senderLabel.className = 'msg-sender';
        if (isUser) {
          senderLabel.innerText = 'You';
        } else {
          senderLabel.innerHTML = '<span>Lyra AI</span>' + 
            (m.isDemoResponse ? '<span class="badge-demo">Demo Mode</span>' : '');
        }

        const bubble = document.createElement('div');
        bubble.className = 'msg-bubble';
        bubble.innerHTML = parseMarkdown(m.text);

        row.appendChild(senderLabel);
        row.appendChild(bubble);
        container.appendChild(row);
      });
      container.scrollTop = container.scrollHeight;
    }

    function openWorkshopAction() {
      vscode.postMessage({ command: 'openVisionWorkshop' });
    }

    // Request initial messages on load
    vscode.postMessage({ command: 'requestInitialMessages' });
  </script>
</body>
</html>`;
    }
}
exports.ChatPanelWebview = ChatPanelWebview;
//# sourceMappingURL=ChatPanelWebview.js.map
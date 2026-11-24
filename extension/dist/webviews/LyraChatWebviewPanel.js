"use strict";
Object.defineProperty(exports, "__esModule", { value: true });
exports.LyraChatWebviewPanel = void 0;
const vscode = require("vscode");
const chatService_1 = require("../services/chatService");
class LyraChatWebviewPanel {
    static currentPanel;
    _panel;
    _extensionUri;
    _chatService = chatService_1.ChatService.getInstance();
    _disposables = [];
    static createOrShow(extensionUri) {
        const column = vscode.window.activeTextEditor
            ? vscode.window.activeTextEditor.viewColumn
            : undefined;
        if (LyraChatWebviewPanel.currentPanel) {
            LyraChatWebviewPanel.currentPanel._panel.reveal(column);
            return;
        }
        const panel = vscode.window.createWebviewPanel('lyraChatFullPanel', 'Lyra AI Platform — Assistant', column || vscode.ViewColumn.One, {
            enableScripts: true,
            retainContextWhenHidden: true,
            localResourceRoots: [extensionUri]
        });
        LyraChatWebviewPanel.currentPanel = new LyraChatWebviewPanel(panel, extensionUri);
    }
    constructor(panel, extensionUri) {
        this._panel = panel;
        this._extensionUri = extensionUri;
        this._panel.onDidDispose(() => this.dispose(), null, this._disposables);
        this._panel.webview.html = this._getHtmlForWebview();
        this._chatService.onDidUpdateMessages((messages) => {
            this.sendMessagesToWebview(messages);
        });
        this._panel.webview.onDidReceiveMessage(async (data) => {
            if (!data || typeof data !== 'object')
                return;
            switch (data.command) {
                case 'sendMessage':
                    if (typeof data.text === 'string' && data.text.trim()) {
                        try {
                            this._panel.webview.postMessage({ command: 'setLoading', loading: true });
                            await this._chatService.sendMessage(data.text);
                        }
                        catch (err) {
                            this._panel.webview.postMessage({ command: 'showError', error: err.message || 'Failed to process message' });
                        }
                        finally {
                            this._panel.webview.postMessage({ command: 'setLoading', loading: false });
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
            }
        }, null, this._disposables);
    }
    sendMessagesToWebview(messages) {
        this._panel.webview.postMessage({
            command: 'updateMessages',
            messages: messages
        });
    }
    dispose() {
        LyraChatWebviewPanel.currentPanel = undefined;
        this._panel.dispose();
        while (this._disposables.length) {
            const x = this._disposables.pop();
            if (x)
                x.dispose();
        }
    }
    _getHtmlForWebview() {
        // Reuses the safe HTML structure
        return `<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8">
  <meta name="viewport" content="width=device-width, initial-scale=1.0">
  <title>Lyra AI Platform Chatbot</title>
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
      max-width: 900px;
      margin: 0 auto;
      border-left: 1px solid var(--border);
      border-right: 1px solid var(--border);
    }
    .chat-header {
      padding: 12px 18px;
      border-bottom: 1px solid var(--border);
      display: flex;
      justify-content: space-between;
      align-items: center;
      background: var(--card-bg);
      backdrop-filter: blur(10px);
    }
    .header-title {
      font-weight: 800;
      font-size: 14px;
      display: flex;
      align-items: center;
      gap: 8px;
      color: #FFFFFF;
      letter-spacing: -0.01em;
    }
    .header-actions { display: flex; gap: 8px; }
    .btn-icon {
      background: rgba(95, 185, 221, 0.1);
      border: 1px solid var(--border);
      color: var(--primary-light);
      padding: 4px 10px;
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
    .chat-messages {
      flex: 1;
      padding: 18px;
      overflow-y: auto;
      display: flex;
      flex-direction: column;
      gap: 14px;
    }
    .msg-row { display: flex; flex-direction: column; max-width: 85%; }
    .msg-user { align-self: flex-end; }
    .msg-asst { align-self: flex-start; }
    .msg-sender {
      font-size: 11px;
      color: var(--vscode-descriptionForeground, #858585);
      margin-bottom: 3px;
      display: flex;
      align-items: center;
      gap: 6px;
    }
    .badge-demo {
      background: rgba(210, 153, 34, 0.2);
      color: var(--tag-demo);
      border: 1px solid rgba(210, 153, 34, 0.4);
      padding: 1px 6px;
      border-radius: 10px;
      font-size: 10px;
      font-weight: 500;
    }
    .msg-bubble {
      padding: 12px 16px;
      border-radius: 8px;
      line-height: 1.6;
      word-break: break-word;
      border: 1px solid var(--border);
    }
    .msg-user .msg-bubble {
      background: var(--user-bubble);
      color: #ffffff;
      border-color: #2b5c8f;
    }
    .msg-asst .msg-bubble {
      background: var(--asst-bubble);
      color: var(--fg);
    }
    .msg-bubble h1, .msg-bubble h2, .msg-bubble h3 {
      margin: 8px 0 4px 0;
      color: #ffffff;
    }
    .msg-bubble p { margin-bottom: 8px; }
    .msg-bubble p:last-child { margin-bottom: 0; }
    .msg-bubble ul, .msg-bubble ol { margin: 6px 0 8px 20px; }
    .msg-bubble li { margin-bottom: 4px; }
    .msg-bubble blockquote {
      border-left: 3px solid var(--primary);
      padding: 6px 12px;
      margin: 8px 0;
      background: rgba(0, 122, 204, 0.1);
      font-size: 12px;
    }
    .msg-bubble code {
      background: rgba(255, 255, 255, 0.1);
      padding: 2px 6px;
      border-radius: 4px;
      font-family: Consolas, monospace;
      font-size: 12px;
    }
    .msg-bubble pre {
      background: #141414;
      padding: 12px;
      border-radius: 6px;
      overflow-x: auto;
      margin: 8px 0;
      border: 1px solid var(--border);
    }
    .msg-bubble pre code { background: transparent; padding: 0; }
    .typing-indicator {
      display: none;
      align-self: flex-start;
      padding: 8px 12px;
      background: var(--asst-bubble);
      border: 1px solid var(--border);
      border-radius: 8px;
      font-size: 12px;
      color: var(--vscode-descriptionForeground, #858585);
      align-items: center;
      gap: 6px;
    }
    .spinner {
      width: 12px;
      height: 12px;
      border: 2px solid var(--border);
      border-top-color: var(--primary);
      border-radius: 50%;
      animation: spin 0.8s linear infinite;
    }
    @keyframes spin { to { transform: rotate(360deg); } }
    .error-banner {
      display: none;
      background: rgba(248, 81, 73, 0.15);
      border: 1px solid #f85149;
      color: #ff7b72;
      padding: 8px 14px;
      font-size: 12px;
      margin: 0 18px 8px 18px;
      border-radius: 4px;
    }
    .quick-chips {
      padding: 0 18px 8px 18px;
      display: flex;
      flex-wrap: wrap;
      gap: 8px;
    }
    .chip {
      background: rgba(255, 255, 255, 0.05);
      border: 1px solid var(--border);
      color: var(--fg);
      padding: 5px 10px;
      border-radius: 14px;
      font-size: 12px;
      cursor: pointer;
    }
    .chip:hover {
      background: rgba(0, 122, 204, 0.2);
      border-color: var(--primary);
      color: #ffffff;
    }
    .chat-footer {
      padding: 12px 18px;
      border-top: 1px solid var(--border);
      background: var(--card-bg);
      display: flex;
      flex-direction: column;
      gap: 8px;
    }
    .input-box-wrapper { display: flex; gap: 8px; align-items: flex-end; }
    textarea {
      flex: 1;
      background: var(--input-bg);
      color: var(--input-fg);
      border: 1px solid var(--border);
      border-radius: 6px;
      padding: 10px 12px;
      font-family: inherit;
      font-size: 13px;
      resize: none;
      min-height: 42px;
      max-height: 140px;
      line-height: 1.4;
    }
    textarea:focus { outline: 1px solid var(--primary); }
    .btn-send {
      background: var(--primary);
      color: var(--primary-fg);
      border: none;
      padding: 10px 16px;
      border-radius: 6px;
      font-weight: 600;
      cursor: pointer;
      font-size: 13px;
      height: 42px;
    }
    .btn-send:hover { opacity: 0.9; }
    .footer-hints {
      font-size: 11px;
      color: var(--vscode-descriptionForeground, #858585);
      display: flex;
      justify-content: space-between;
    }
  </style>
</head>
<body>
  <div class="chat-header">
    <div class="header-title">
      <span>Lyra AI Platform Assistant</span>
    </div>
    <div class="header-actions">
      <button class="btn-icon" onclick="triggerNewChat()">New Chat</button>
      <button class="btn-icon" onclick="triggerClearChat()">Clear</button>
    </div>
  </div>

  <div class="chat-messages" id="messagesContainer"></div>

  <div class="typing-indicator" id="typingIndicator">
    <div class="spinner"></div>
    <span>Lyra AI is processing...</span>
  </div>

  <div class="error-banner" id="errorBanner"></div>

  <div class="quick-chips">
    <div class="chip" onclick="explainCodeAction()">Explain Selected Code</div>
    <div class="chip" onclick="sendQuickPrompt('How does YOLOv8-OBB training work in Lyra?')">YOLO-OBB Info</div>
    <div class="chip" onclick="sendQuickPrompt('What features does Lyra AI Platform provide?')">Platform Features</div>
  </div>

  <div class="chat-footer">
    <div class="input-box-wrapper">
      <textarea id="messageInput" placeholder="Ask Lyra AI anything... (Enter to send, Shift+Enter for new line)" rows="1"></textarea>
      <button class="btn-send" id="sendBtn" onclick="handleSend()">Send</button>
    </div>
    <div class="footer-hints">
      <span>Enter: Send | Shift+Enter: New line</span>
      <span style="color: var(--primary-light);">Hardware Accelerated Engine</span>
    </div>
  </div>

  <script>
    const vscode = acquireVsCodeApi();
    const container = document.getElementById('messagesContainer');
    const input = document.getElementById('messageInput');
    const typingIndicator = document.getElementById('typingIndicator');
    const errorBanner = document.getElementById('errorBanner');

    input.addEventListener('input', function() {
      this.style.height = 'auto';
      this.style.height = Math.min(this.scrollHeight, 140) + 'px';
    });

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
      vscode.postMessage({ command: 'sendMessage', text: text });
    }

    function triggerNewChat() { vscode.postMessage({ command: 'newChat' }); }
    function triggerClearChat() { vscode.postMessage({ command: 'clearChat' }); }
    function explainCodeAction() { vscode.postMessage({ command: 'explainSelectedCode' }); }
    function sendQuickPrompt(t) { vscode.postMessage({ command: 'sendMessage', text: t }); }

    function parseMarkdown(md) {
      if (!md) return '';
      const b = String.fromCharCode(96);
      const codeBlockRegex = new RegExp(b + b + b + '([\\s\\S]*?)' + b + b + b, 'gm');
      const inlineCodeRegex = new RegExp(b + '([^' + b + ']+)' + b, 'gm');

      let html = md
        .replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;')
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

    window.addEventListener('message', event => {
      const msg = event.data;
      switch (msg.command) {
        case 'updateMessages':
          renderMessages(msg.messages || []);
          break;
        case 'setLoading':
          typingIndicator.style.display = msg.loading ? 'flex' : 'none';
          if (msg.loading) container.scrollTop = container.scrollHeight;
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

    vscode.postMessage({ command: 'requestInitialMessages' });
  </script>
</body>
</html>`;
    }
}
exports.LyraChatWebviewPanel = LyraChatWebviewPanel;
//# sourceMappingURL=LyraChatWebviewPanel.js.map
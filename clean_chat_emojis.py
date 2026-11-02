import re

emojis = ['⚡', '🖼️', '📹', '🚀', '📁', '⚙️', '⚠️', '✅', '💡', '📐', '🎯', '📦', '💬', '🌐', '➕', '📥', '▶', '✨', '🏷️', '🚗', '🚚', '🚢', '↗️', '⚙', '💾', '🔍']

files = [
    'extension/src/webviews/ChatPanelWebview.ts',
    'extension/src/webviews/LyraChatWebviewPanel.ts',
    'extension/src/services/chatService.ts'
]

for fp in files:
    with open(fp, 'r', encoding='utf-8') as f:
        text = f.read()
    for e in emojis:
        text = text.replace(e, '')
    with open(fp, 'w', encoding='utf-8') as f:
        f.write(text)
    print(f"Cleaned emojis from {fp}")

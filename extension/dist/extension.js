"use strict";
Object.defineProperty(exports, "__esModule", { value: true });
exports.activate = activate;
exports.deactivate = deactivate;
const vscode = require("vscode");
const apiClient_1 = require("./apiClient");
const lyraTreeProviders_1 = require("./providers/lyraTreeProviders");
const TrainingDashboardWebview_1 = require("./webviews/TrainingDashboardWebview");
const InferenceStudioWebview_1 = require("./webviews/InferenceStudioWebview");
const ChatPanelWebview_1 = require("./webviews/ChatPanelWebview");
const LyraChatWebviewPanel_1 = require("./webviews/LyraChatWebviewPanel");
const chatService_1 = require("./services/chatService");
let statusBarItem;
function activate(context) {
    console.log('Lyra AI Platform extension is activating...');
    // Initialize Providers
    const deviceProvider = new lyraTreeProviders_1.DeviceTreeProvider();
    const datasetProvider = new lyraTreeProviders_1.DatasetTreeProvider();
    const jobProvider = new lyraTreeProviders_1.JobTreeProvider();
    const modelProvider = new lyraTreeProviders_1.ModelTreeProvider();
    const chatViewProvider = new ChatPanelWebview_1.ChatPanelWebview(context.extensionUri);
    // Register Chatbot Sidebar WebviewView
    context.subscriptions.push(vscode.window.registerWebviewViewProvider(ChatPanelWebview_1.ChatPanelWebview.viewType, chatViewProvider));
    // Register Tree Views
    context.subscriptions.push(vscode.window.registerTreeDataProvider('lyra-devices', deviceProvider), vscode.window.registerTreeDataProvider('lyra-datasets', datasetProvider), vscode.window.registerTreeDataProvider('lyra-training', new TrainingLaunchpadProvider()), vscode.window.registerTreeDataProvider('lyra-jobs', jobProvider), vscode.window.registerTreeDataProvider('lyra-models', modelProvider));
    // Status Bar Item
    statusBarItem = vscode.window.createStatusBarItem(vscode.StatusBarAlignment.Right, 100);
    statusBarItem.command = 'lyra.openInferenceStudio';
    statusBarItem.text = '$(zap) Lyra AI Studio';
    statusBarItem.tooltip = 'Click to open Lyra AI Vision & Training Studio';
    statusBarItem.show();
    context.subscriptions.push(statusBarItem);
    updateStatusBar();
    // 1. Command: Open Lyra AI Vision & Training Studio
    context.subscriptions.push(vscode.commands.registerCommand('lyra.openPlatform', () => {
        InferenceStudioWebview_1.InferenceStudioWebview.createOrShow(context.extensionUri, undefined, 'train');
    }));
    // 2. Command: Start New Chat
    context.subscriptions.push(vscode.commands.registerCommand('lyra.newChat', () => {
        chatService_1.ChatService.getInstance().startNewChat();
        LyraChatWebviewPanel_1.LyraChatWebviewPanel.createOrShow(context.extensionUri);
        vscode.window.showInformationMessage('Lyra AI: New conversation started.');
    }));
    // 3. Command: Clear Chat Conversation
    context.subscriptions.push(vscode.commands.registerCommand('lyra.clearChat', async () => {
        const confirm = await vscode.window.showWarningMessage('Clear all messages from the current conversation?', { modal: true }, 'Clear Conversation');
        if (confirm === 'Clear Conversation') {
            chatService_1.ChatService.getInstance().clearChat();
            vscode.window.showInformationMessage('Lyra AI: Conversation cleared.');
        }
    }));
    // 4. Command: Explain Selected Code (with security confirmation)
    context.subscriptions.push(vscode.commands.registerCommand('lyra.explainCode', async () => {
        const editor = vscode.window.activeTextEditor;
        if (!editor) {
            vscode.window.showWarningMessage('Lyra AI: Open a file and select code to explain.');
            return;
        }
        const selection = editor.selection;
        const selectedText = editor.document.getText(selection).trim();
        if (!selectedText) {
            vscode.window.showWarningMessage('Lyra AI: Please select the code you want explained.');
            return;
        }
        // Explicit user confirmation before processing source code (Phase 2 Security requirement)
        const fileName = editor.document.fileName.split(/[\\\\/]/).pop() || 'selected code';
        const lineCount = selection.end.line - selection.start.line + 1;
        const userChoice = await vscode.window.showInformationMessage(`Send ${lineCount} lines from "${fileName}" to Lyra AI Platform for explanation?`, { modal: true }, 'Confirm & Explain', 'Cancel');
        if (userChoice === 'Confirm & Explain') {
            LyraChatWebviewPanel_1.LyraChatWebviewPanel.createOrShow(context.extensionUri);
            await chatService_1.ChatService.getInstance().sendMessage(`Please explain the following code snippet from ${fileName} (lines ${selection.start.line + 1}-${selection.end.line + 1}):`, selectedText);
        }
    }));
    // 5. Command: Configure Backend Connection
    context.subscriptions.push(vscode.commands.registerCommand('lyra.connectBackend', async () => {
        const currentUrl = apiClient_1.LyraApiClient.getBaseUrl();
        const newUrl = await vscode.window.showInputBox({
            title: 'Configure Lyra AI Platform Backend Server',
            prompt: 'Enter Backend URL (e.g. http://<HOST_LAN_IP>:8000)',
            value: currentUrl,
            ignoreFocusOut: true
        });
        if (newUrl) {
            await vscode.workspace.getConfiguration('lyra').update('backendUrl', newUrl.trim(), vscode.ConfigurationTarget.Global);
            InferenceStudioWebview_1.InferenceStudioWebview.broadcastBackendUrl(apiClient_1.LyraApiClient.getBaseUrl());
            vscode.window.showInformationMessage(`Lyra AI: Backend URL updated to ${newUrl.trim()}`);
            refreshAll();
            updateStatusBar();
        }
    }));
    // Sync live configuration changes (e.g. lyra.backendUrl updated in Settings)
    context.subscriptions.push(vscode.workspace.onDidChangeConfiguration((e) => {
        if (e.affectsConfiguration('lyra.backendUrl')) {
            InferenceStudioWebview_1.InferenceStudioWebview.broadcastBackendUrl(apiClient_1.LyraApiClient.getBaseUrl());
            refreshAll();
            updateStatusBar();
        }
    }));
    // 6. Command: Open Training Dashboard
    context.subscriptions.push(vscode.commands.registerCommand('lyra.openTrainingDashboard', (datasetPath) => {
        TrainingDashboardWebview_1.TrainingDashboardWebview.createOrShow(context.extensionUri, datasetPath);
    }));
    // 7. Command: Open Inference Studio
    context.subscriptions.push(vscode.commands.registerCommand('lyra.openInferenceStudio', (imagePath) => {
        InferenceStudioWebview_1.InferenceStudioWebview.createOrShow(context.extensionUri, imagePath, 'image');
    }));
    // Command: Open Camera Tab (Reveals studio in webcam view without opening extra tabs)
    context.subscriptions.push(vscode.commands.registerCommand('lyra.openCameraTab', () => {
        InferenceStudioWebview_1.InferenceStudioWebview.createOrShow(context.extensionUri, undefined, 'webcam', undefined, false);
    }));
    // Command: Open Table OCR Studio (Reveals studio in OCR tab without opening extra tabs)
    context.subscriptions.push(vscode.commands.registerCommand('lyra.openTableOcr', () => {
        InferenceStudioWebview_1.InferenceStudioWebview.createOrShow(context.extensionUri, undefined, 'ocr', undefined, false);
    }));
    // Command: Open Whisper Speech Studio (Reveals studio in Whisper tab without opening extra tabs)
    context.subscriptions.push(vscode.commands.registerCommand('lyra.openWhisperStudio', () => {
        InferenceStudioWebview_1.InferenceStudioWebview.createOrShow(context.extensionUri, undefined, 'whisper', undefined, false);
    }));
    context.subscriptions.push(vscode.commands.registerCommand('lyra.openLlmStudio', () => {
        InferenceStudioWebview_1.InferenceStudioWebview.createOrShow(context.extensionUri, undefined, 'llm', undefined, false);
    }));
    context.subscriptions.push(vscode.commands.registerCommand('lyra.openArena', () => {
        InferenceStudioWebview_1.InferenceStudioWebview.createOrShow(context.extensionUri, undefined, 'arena', undefined, false);
    }));
    context.subscriptions.push(vscode.commands.registerCommand('lyra.openMulticam', () => {
        InferenceStudioWebview_1.InferenceStudioWebview.createOrShow(context.extensionUri, undefined, 'multicam', undefined, false);
    }));
    // 8. Command: Generate Demo YOLO-OBB Dataset
    context.subscriptions.push(vscode.commands.registerCommand('lyra.createSampleDataset', async () => {
        try {
            vscode.window.showInformationMessage('Generating demo YOLOv8-OBB dataset...');
            const res = await apiClient_1.LyraApiClient.createSampleDataset();
            datasetProvider.setDataset({
                valid: true,
                train_images_count: res.train_samples,
                classes: res.classes,
                path: res.dataset_dir
            });
            vscode.window.showInformationMessage(`Demo dataset generated with ${res.train_samples} samples!`, 'Open Training Studio').then(selection => {
                if (selection === 'Open Training Studio') {
                    vscode.commands.executeCommand('lyra.openTrainingDashboard', res.yaml_file);
                }
            });
        }
        catch (e) {
            vscode.window.showErrorMessage(`Failed to generate demo dataset: ${e.message}`);
        }
    }));
    // 9. Command: Validate Label Studio Export Directory
    context.subscriptions.push(vscode.commands.registerCommand('lyra.validateDataset', async () => {
        const uri = await vscode.window.showOpenDialog({
            canSelectFiles: false,
            canSelectFolders: true,
            canSelectMany: false,
            openLabel: 'Select Label Studio Export Directory'
        });
        if (!uri || uri.length === 0) {
            return;
        }
        const folderPath = uri[0].fsPath;
        try {
            const val = await apiClient_1.LyraApiClient.validateDataset(folderPath);
            datasetProvider.setDataset(val);
            if (val.valid) {
                vscode.window.showInformationMessage(`Validated YOLOv8-OBB dataset! ${val.train_images_count} images, ${val.num_classes} classes.`, 'Open Training Studio').then(sel => {
                    if (sel === 'Open Training Studio') {
                        vscode.commands.executeCommand('lyra.openTrainingDashboard', val.yaml_file || folderPath);
                    }
                });
            }
            else {
                vscode.window.showWarningMessage(`Dataset validation issue: ${val.error || 'No valid images found'}`);
            }
        }
        catch (err) {
            vscode.window.showErrorMessage(`Validation failed: ${err.message}`);
        }
    }));
    // 10. Command: Open Web Dashboard in Browser
    context.subscriptions.push(vscode.commands.registerCommand('lyra.openWebDashboard', () => {
        const baseUrl = apiClient_1.LyraApiClient.getBaseUrl();
        vscode.env.openExternal(vscode.Uri.parse(baseUrl));
    }));
    // 11. Command: Refresh All
    context.subscriptions.push(vscode.commands.registerCommand('lyra.refreshAll', () => {
        refreshAll();
    }));
    // 12. Command: Infer Active File
    context.subscriptions.push(vscode.commands.registerCommand('lyra.inferActiveFile', (fileUri) => {
        const targetPath = fileUri ? fileUri.fsPath : vscode.window.activeTextEditor?.document.uri.fsPath;
        if (targetPath) {
            vscode.commands.executeCommand('lyra.openInferenceStudio', targetPath);
        }
        else {
            vscode.window.showWarningMessage('Please right-click an image file to run inference.');
        }
    }));
    function refreshAll() {
        deviceProvider.refresh();
        datasetProvider.refresh();
        jobProvider.refresh();
        modelProvider.refresh();
    }
    async function updateStatusBar() {
        try {
            const dev = await apiClient_1.LyraApiClient.getDevices();
            let creditText = '';
            try {
                const auth = await apiClient_1.LyraApiClient.getAuthStatus();
                if (auth && auth.client && auth.client.credits_remaining !== undefined) {
                    creditText = ` | $(credit-card) ${auth.client.credits_remaining} Cr`;
                }
            }
            catch { }
            if (dev && dev.cuda_available && dev.devices && dev.devices.length > 0) {
                statusBarItem.text = `$(zap) Lyra: GPU${creditText}`;
                statusBarItem.tooltip = `NVIDIA CUDA Active: ${dev.devices[0].name} (${dev.devices[0].total_memory_gb} GB VRAM)`;
            }
            else {
                statusBarItem.text = `$(zap) Lyra: CPU${creditText}`;
                statusBarItem.tooltip = 'Lyra Engine Online (CPU Multi-threading)';
            }
            statusBarItem.backgroundColor = undefined;
        }
        catch {
            statusBarItem.text = `$(zap) Lyra: Studio`;
            statusBarItem.backgroundColor = undefined;
        }
    }
    // 13. Command: Start Backend Server from VS Code (Cross-platform: Windows, macOS, Linux)
    context.subscriptions.push(vscode.commands.registerCommand('lyra.startBackend', () => {
        let terminal = vscode.window.terminals.find(t => t.name === 'AreneSha Engine');
        if (!terminal) {
            terminal = vscode.window.createTerminal('AreneSha Engine');
        }
        terminal.show();
        const isWin = process.platform === 'win32';
        const cmd = isWin
            ? 'cd backend && python app.py'
            : 'cd backend && (command -v python3 >/dev/null 2>&1 && python3 app.py || python app.py)';
        terminal.sendText(cmd);
        vscode.window.showInformationMessage('Starting Lyra CPU Engine on http://127.0.0.1:8000...');
    }));
    const timer = setInterval(updateStatusBar, 15000);
    context.subscriptions.push({ dispose: () => clearInterval(timer) });
}
class TrainingLaunchpadProvider {
    getTreeItem(element) {
        return element;
    }
    async getChildren() {
        // const dashOverviewItem = new vscode.TreeItem('Overview Dashboard', vscode.TreeItemCollapsibleState.None);
        // dashOverviewItem.iconPath = new vscode.ThemeIcon('dashboard');
        // dashOverviewItem.command = { command: 'lyra.openPlatform', title: 'Open Dashboard' };
        const trainItem = new vscode.TreeItem('Model Training Launchpad', vscode.TreeItemCollapsibleState.None);
        trainItem.iconPath = new vscode.ThemeIcon('rocket');
        trainItem.command = { command: 'lyra.openTrainingDashboard', title: 'Open Training' };
        const studioItem = new vscode.TreeItem('Inference Studio (YOLO Vision)', vscode.TreeItemCollapsibleState.None);
        studioItem.iconPath = new vscode.ThemeIcon('zap');
        studioItem.command = { command: 'lyra.openInferenceStudio', title: 'Open Studio' };
        const cameraItem = new vscode.TreeItem('Live Camera Stream & MOT', vscode.TreeItemCollapsibleState.None);
        cameraItem.iconPath = new vscode.ThemeIcon('device-camera-video');
        cameraItem.command = { command: 'lyra.openCameraTab', title: 'Open Camera' };
        const ocrItem = new vscode.TreeItem('Table OCR & Extraction Studio', vscode.TreeItemCollapsibleState.None);
        ocrItem.iconPath = new vscode.ThemeIcon('table');
        ocrItem.command = { command: 'lyra.openTableOcr', title: 'Open Table OCR' };
        const whisperItem = new vscode.TreeItem('Whisper Speech Studio', vscode.TreeItemCollapsibleState.None);
        whisperItem.iconPath = new vscode.ThemeIcon('unmute');
        whisperItem.command = { command: 'lyra.openWhisperStudio', title: 'Open Whisper Studio' };
        // const llmItem = new vscode.TreeItem('LLM Reasoning Studio', vscode.TreeItemCollapsibleState.None);
        // llmItem.iconPath = new vscode.ThemeIcon('hubot');
        // llmItem.command = { command: 'lyra.openLlmStudio', title: 'Open LLM Studio' };
        const arenaItem = new vscode.TreeItem('Model Arena & Benchmark', vscode.TreeItemCollapsibleState.None);
        arenaItem.iconPath = new vscode.ThemeIcon('graph');
        arenaItem.command = { command: 'lyra.openArena', title: 'Open Model Arena' };
        // const multicamItem = new vscode.TreeItem('Multi-Camera Hub', vscode.TreeItemCollapsibleState.None);
        // multicamItem.iconPath = new vscode.ThemeIcon('broadcast');
        // multicamItem.command = { command: 'lyra.openMulticam', title: 'Open Multi-Camera Hub' };
        const startServerItem = new vscode.TreeItem('Start Backend Server (Port 8000)', vscode.TreeItemCollapsibleState.None);
        startServerItem.iconPath = new vscode.ThemeIcon('play');
        startServerItem.command = { command: 'lyra.startBackend', title: 'Start Backend' };
        const chatItem = new vscode.TreeItem('Open AI Assistant Chat', vscode.TreeItemCollapsibleState.None);
        chatItem.iconPath = new vscode.ThemeIcon('comment-discussion');
        chatItem.command = { command: 'lyra.newChat', title: 'Chatbot' };
        const dashItem = new vscode.TreeItem('Open Web Browser Studio', vscode.TreeItemCollapsibleState.None);
        dashItem.iconPath = new vscode.ThemeIcon('globe');
        dashItem.command = { command: 'lyra.openWebDashboard', title: 'Open Web Dashboard' };
        return [
            trainItem,
            studioItem,
            cameraItem,
            ocrItem,
            whisperItem,
            // llmItem,
            arenaItem,
            // multicamItem,
            startServerItem,
            chatItem,
            dashItem
        ];
    }
}
function deactivate() {
    if (statusBarItem) {
        statusBarItem.dispose();
    }
}
//# sourceMappingURL=extension.js.map
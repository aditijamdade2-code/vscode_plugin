"use strict";
Object.defineProperty(exports, "__esModule", { value: true });
exports.ModelTreeProvider = exports.JobTreeProvider = exports.DatasetTreeProvider = exports.DeviceTreeProvider = void 0;
const vscode = require("vscode");
const apiClient_1 = require("../apiClient");
class DeviceTreeProvider {
    _onDidChangeTreeData = new vscode.EventEmitter();
    onDidChangeTreeData = this._onDidChangeTreeData.event;
    refresh() {
        this._onDidChangeTreeData.fire();
    }
    getTreeItem(element) {
        return element;
    }
    async getChildren(element) {
        if (element) {
            return [];
        }
        try {
            const info = await apiClient_1.LyraApiClient.getDevices();
            const baseUrl = apiClient_1.LyraApiClient.getBaseUrl();
            const items = [];
            // Backend Connection Item
            const connItem = new vscode.TreeItem(`Backend: ${baseUrl}`, vscode.TreeItemCollapsibleState.None);
            connItem.iconPath = new vscode.ThemeIcon('plug');
            connItem.description = 'Online';
            connItem.tooltip = 'Click to configure backend URL';
            connItem.command = { command: 'lyra.connectBackend', title: 'Change Backend URL' };
            items.push(connItem);
            // Compute Engine Item (Dynamic GPU / CPU)
            if (info.cuda_available && info.devices && info.devices.length > 0) {
                const primaryGpu = info.devices[0];
                const computeItem = new vscode.TreeItem(`Engine: CUDA GPU Acceleration`, vscode.TreeItemCollapsibleState.None);
                computeItem.iconPath = new vscode.ThemeIcon('zap');
                computeItem.description = primaryGpu.name;
                items.push(computeItem);
                const vramItem = new vscode.TreeItem(`GPU VRAM: ${primaryGpu.total_memory_gb || 'Dedicated'} GB`, vscode.TreeItemCollapsibleState.None);
                vramItem.iconPath = new vscode.ThemeIcon('dashboard');
                vramItem.description = 'NVIDIA CUDA Active';
                items.push(vramItem);
            }
            else {
                const computeItem = new vscode.TreeItem('Engine: CPU Mode', vscode.TreeItemCollapsibleState.None);
                computeItem.iconPath = new vscode.ThemeIcon('server-process');
                computeItem.description = 'CPU Host';
                items.push(computeItem);
                const cores = info.cpu_cores || 4;
                const ram = info.ram_gb || 16;
                const cpuItem = new vscode.TreeItem(`Cores: ${cores} vCPUs`, vscode.TreeItemCollapsibleState.None);
                cpuItem.iconPath = new vscode.ThemeIcon('circuit-board');
                cpuItem.description = `${ram} GB RAM`;
                items.push(cpuItem);
            }
            // PyTorch runtime
            const torchItem = new vscode.TreeItem(`PyTorch: ${info.torch_version}`, vscode.TreeItemCollapsibleState.None);
            torchItem.iconPath = new vscode.ThemeIcon('file-code');
            items.push(torchItem);
            return items;
        }
        catch (err) {
            const errItem = new vscode.TreeItem('Backend Offline', vscode.TreeItemCollapsibleState.None);
            errItem.iconPath = new vscode.ThemeIcon('error');
            errItem.description = 'Cannot connect';
            errItem.tooltip = `Check if backend server is running: ${err.message}`;
            errItem.command = { command: 'lyra.connectBackend', title: 'Reconnect' };
            return [errItem];
        }
    }
}
exports.DeviceTreeProvider = DeviceTreeProvider;
class DatasetTreeProvider {
    _onDidChangeTreeData = new vscode.EventEmitter();
    onDidChangeTreeData = this._onDidChangeTreeData.event;
    currentDataset = null;
    refresh() {
        this._onDidChangeTreeData.fire();
    }
    setDataset(data) {
        this.currentDataset = data;
        this.refresh();
    }
    getTreeItem(element) {
        return element;
    }
    async getChildren(element) {
        if (element) {
            return [];
        }
        const items = [];
        // Action 1: Select Label Studio Export
        const selectItem = new vscode.TreeItem('Select Label Studio Folder...', vscode.TreeItemCollapsibleState.None);
        selectItem.iconPath = new vscode.ThemeIcon('folder-opened');
        selectItem.command = { command: 'lyra.validateDataset', title: 'Select Folder' };
        items.push(selectItem);
        // Action 2: Generate Demo Dataset
        const genItem = new vscode.TreeItem('Generate Demo YOLO-OBB Dataset', vscode.TreeItemCollapsibleState.None);
        genItem.iconPath = new vscode.ThemeIcon('sparkle');
        genItem.command = { command: 'lyra.createSampleDataset', title: 'Generate Demo' };
        items.push(genItem);
        if (this.currentDataset) {
            const statusItem = new vscode.TreeItem(`Dataset: ${this.currentDataset.valid ? 'Valid OBB' : 'Invalid'}`, vscode.TreeItemCollapsibleState.None);
            statusItem.iconPath = new vscode.ThemeIcon(this.currentDataset.valid ? 'check' : 'warning');
            statusItem.description = `${this.currentDataset.train_images_count || 0} train images`;
            items.push(statusItem);
            if (this.currentDataset.classes) {
                const classNames = Array.isArray(this.currentDataset.classes)
                    ? this.currentDataset.classes.join(', ')
                    : JSON.stringify(this.currentDataset.classes);
                const classesItem = new vscode.TreeItem(`Classes: ${classNames}`, vscode.TreeItemCollapsibleState.None);
                classesItem.iconPath = new vscode.ThemeIcon('tag');
                items.push(classesItem);
            }
        }
        return items;
    }
}
exports.DatasetTreeProvider = DatasetTreeProvider;
class JobTreeProvider {
    _onDidChangeTreeData = new vscode.EventEmitter();
    onDidChangeTreeData = this._onDidChangeTreeData.event;
    refresh() {
        this._onDidChangeTreeData.fire();
    }
    getTreeItem(element) {
        return element;
    }
    async getChildren(element) {
        if (element) {
            return [];
        }
        try {
            const jobs = await apiClient_1.LyraApiClient.getJobs();
            if (jobs.length === 0) {
                const emptyItem = new vscode.TreeItem('No jobs recorded', vscode.TreeItemCollapsibleState.None);
                emptyItem.iconPath = new vscode.ThemeIcon('info');
                emptyItem.description = 'Launch from Dashboard';
                return [emptyItem];
            }
            return jobs.slice().reverse().map(j => {
                const item = new vscode.TreeItem(`${j.model_name} [${j.status.toUpperCase()}]`, vscode.TreeItemCollapsibleState.None);
                item.description = `Ep ${j.current_epoch}/${j.epochs} (${j.progress}%)`;
                item.tooltip = `ID: ${j.id}\nDevice: ${j.device}\nmAP50: ${j.metrics?.mAP50 ?? '-'}`;
                if (j.status === 'running') {
                    item.iconPath = new vscode.ThemeIcon('loading~spin');
                }
                else if (j.status === 'completed') {
                    item.iconPath = new vscode.ThemeIcon('pass');
                }
                else if (j.status === 'cancelled') {
                    item.iconPath = new vscode.ThemeIcon('circle-slash');
                }
                else {
                    item.iconPath = new vscode.ThemeIcon('error');
                }
                item.command = {
                    command: 'lyra.openTrainingDashboard',
                    title: 'View Job'
                };
                return item;
            });
        }
        catch (e) {
            const errItem = new vscode.TreeItem('Backend unreachable', vscode.TreeItemCollapsibleState.None);
            errItem.iconPath = new vscode.ThemeIcon('warning');
            return [errItem];
        }
    }
}
exports.JobTreeProvider = JobTreeProvider;
class ModelTreeProvider {
    _onDidChangeTreeData = new vscode.EventEmitter();
    onDidChangeTreeData = this._onDidChangeTreeData.event;
    refresh() {
        this._onDidChangeTreeData.fire();
    }
    getTreeItem(element) {
        return element;
    }
    async getChildren(element) {
        if (element) {
            return [];
        }
        try {
            const models = await apiClient_1.LyraApiClient.getModels();
            return models.map(m => {
                const item = new vscode.TreeItem(m.name, vscode.TreeItemCollapsibleState.None);
                item.description = m.type === 'custom' ? 'Trained (best.pt)' : 'Pretrained Base';
                item.iconPath = new vscode.ThemeIcon(m.type === 'custom' ? 'star-full' : 'package');
                item.tooltip = `Path: ${m.path}\nSource: ${m.source}`;
                item.command = {
                    command: 'lyra.openInferenceStudio',
                    title: 'Test in Inference Studio'
                };
                return item;
            });
        }
        catch (e) {
            return [new vscode.TreeItem('Models list unavailable', vscode.TreeItemCollapsibleState.None)];
        }
    }
}
exports.ModelTreeProvider = ModelTreeProvider;
//# sourceMappingURL=lyraTreeProviders.js.map
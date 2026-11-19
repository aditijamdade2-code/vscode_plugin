import * as vscode from 'vscode';
import { LyraApiClient, DeviceInfo, JobRecord, ModelItem } from '../apiClient';

export class DeviceTreeProvider implements vscode.TreeDataProvider<vscode.TreeItem> {
  private _onDidChangeTreeData: vscode.EventEmitter<vscode.TreeItem | undefined | null | void> = new vscode.EventEmitter<vscode.TreeItem | undefined | null | void>();
  readonly onDidChangeTreeData: vscode.Event<vscode.TreeItem | undefined | null | void> = this._onDidChangeTreeData.event;

  refresh(): void {
    this._onDidChangeTreeData.fire();
  }

  getTreeItem(element: vscode.TreeItem): vscode.TreeItem {
    return element;
  }

  async getChildren(element?: vscode.TreeItem): Promise<vscode.TreeItem[]> {
    if (element) {
      return [];
    }

    try {
      const info = await LyraApiClient.getDevices();
      const baseUrl = LyraApiClient.getBaseUrl();
      const items: vscode.TreeItem[] = [];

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
      } else {
        const computeItem = new vscode.TreeItem('Engine: CPU Mode', vscode.TreeItemCollapsibleState.None);
        computeItem.iconPath = new vscode.ThemeIcon('server-process');
        computeItem.description = 'CPU Host';
        items.push(computeItem);

        const cores = (info as any).cpu_cores || 4;
        const ram = (info as any).ram_gb || 16;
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
    } catch (err: any) {
      const errItem = new vscode.TreeItem('Backend Offline', vscode.TreeItemCollapsibleState.None);
      errItem.iconPath = new vscode.ThemeIcon('error');
      errItem.description = 'Cannot connect';
      errItem.tooltip = `Check if backend server is running: ${err.message}`;
      errItem.command = { command: 'lyra.connectBackend', title: 'Reconnect' };
      return [errItem];
    }
  }
}

export class DatasetTreeProvider implements vscode.TreeDataProvider<vscode.TreeItem> {
  private _onDidChangeTreeData = new vscode.EventEmitter<vscode.TreeItem | undefined | null | void>();
  readonly onDidChangeTreeData = this._onDidChangeTreeData.event;
  private currentDataset: any = null;

  refresh(): void {
    this._onDidChangeTreeData.fire();
  }

  setDataset(data: any) {
    this.currentDataset = data;
    this.refresh();
  }

  getTreeItem(element: vscode.TreeItem): vscode.TreeItem {
    return element;
  }

  async getChildren(element?: vscode.TreeItem): Promise<vscode.TreeItem[]> {
    if (element) {
      return [];
    }

    const items: vscode.TreeItem[] = [];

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
      const statusItem = new vscode.TreeItem(
        `Dataset: ${this.currentDataset.valid ? 'Valid OBB' : 'Invalid'}`,
        vscode.TreeItemCollapsibleState.None
      );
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

export class JobTreeProvider implements vscode.TreeDataProvider<vscode.TreeItem> {
  private _onDidChangeTreeData = new vscode.EventEmitter<vscode.TreeItem | undefined | null | void>();
  readonly onDidChangeTreeData = this._onDidChangeTreeData.event;

  refresh(): void {
    this._onDidChangeTreeData.fire();
  }

  getTreeItem(element: vscode.TreeItem): vscode.TreeItem {
    return element;
  }

  async getChildren(element?: vscode.TreeItem): Promise<vscode.TreeItem[]> {
    if (element) {
      return [];
    }

    try {
      const jobs = await LyraApiClient.getJobs();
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
        } else if (j.status === 'completed') {
          item.iconPath = new vscode.ThemeIcon('pass');
        } else if (j.status === 'cancelled') {
          item.iconPath = new vscode.ThemeIcon('circle-slash');
        } else {
          item.iconPath = new vscode.ThemeIcon('error');
        }

        item.command = {
          command: 'lyra.openTrainingDashboard',
          title: 'View Job'
        };
        return item;
      });
    } catch (e) {
      const errItem = new vscode.TreeItem('Backend unreachable', vscode.TreeItemCollapsibleState.None);
      errItem.iconPath = new vscode.ThemeIcon('warning');
      return [errItem];
    }
  }
}

export class ModelTreeProvider implements vscode.TreeDataProvider<vscode.TreeItem> {
  private _onDidChangeTreeData = new vscode.EventEmitter<vscode.TreeItem | undefined | null | void>();
  readonly onDidChangeTreeData = this._onDidChangeTreeData.event;

  refresh(): void {
    this._onDidChangeTreeData.fire();
  }

  getTreeItem(element: vscode.TreeItem): vscode.TreeItem {
    return element;
  }

  async getChildren(element?: vscode.TreeItem): Promise<vscode.TreeItem[]> {
    if (element) {
      return [];
    }

    try {
      const models = await LyraApiClient.getModels();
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
    } catch (e) {
      return [new vscode.TreeItem('Models list unavailable', vscode.TreeItemCollapsibleState.None)];
    }
  }
}

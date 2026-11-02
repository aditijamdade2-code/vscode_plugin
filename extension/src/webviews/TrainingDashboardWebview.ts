import * as vscode from 'vscode';
import { InferenceStudioWebview } from './InferenceStudioWebview';

export class TrainingDashboardWebview {
  public static currentPanel: TrainingDashboardWebview | undefined;
  private readonly _panel: vscode.WebviewPanel;
  private readonly _extensionUri: vscode.Uri;
  private _disposables: vscode.Disposable[] = [];

  public static createOrShow(extensionUri: vscode.Uri, defaultDatasetPath?: string) {
    InferenceStudioWebview.createOrShow(extensionUri, undefined, 'train', defaultDatasetPath);
  }

  public constructor(panel: vscode.WebviewPanel, extensionUri: vscode.Uri, defaultDatasetPath?: string) {
    this._panel = panel;
    this._extensionUri = extensionUri;

    this._panel.onDidDispose(() => this.dispose(), null, this._disposables);
    this._panel.webview.html = InferenceStudioWebview.getHtml('train', defaultDatasetPath);
  }

  public sendDatasetPath(path: string) {
    InferenceStudioWebview.currentPanel?.setDatasetPath(path);
  }

  public dispose() {
    TrainingDashboardWebview.currentPanel = undefined;
    this._panel.dispose();
    while (this._disposables.length) {
      const x = this._disposables.pop();
      if (x) {
        x.dispose();
      }
    }
  }
}

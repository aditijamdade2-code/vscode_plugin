"use strict";
Object.defineProperty(exports, "__esModule", { value: true });
exports.TrainingDashboardWebview = void 0;
const InferenceStudioWebview_1 = require("./InferenceStudioWebview");
class TrainingDashboardWebview {
    static currentPanel;
    _panel;
    _extensionUri;
    _disposables = [];
    static createOrShow(extensionUri, defaultDatasetPath) {
        InferenceStudioWebview_1.InferenceStudioWebview.createOrShow(extensionUri, undefined, 'train', defaultDatasetPath);
    }
    constructor(panel, extensionUri, defaultDatasetPath) {
        this._panel = panel;
        this._extensionUri = extensionUri;
        this._panel.onDidDispose(() => this.dispose(), null, this._disposables);
        this._panel.webview.html = InferenceStudioWebview_1.InferenceStudioWebview.getHtml('train', defaultDatasetPath);
    }
    sendDatasetPath(path) {
        InferenceStudioWebview_1.InferenceStudioWebview.currentPanel?.setDatasetPath(path);
    }
    dispose() {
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
exports.TrainingDashboardWebview = TrainingDashboardWebview;
//# sourceMappingURL=TrainingDashboardWebview.js.map
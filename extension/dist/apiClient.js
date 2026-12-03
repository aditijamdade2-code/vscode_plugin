"use strict";
Object.defineProperty(exports, "__esModule", { value: true });
exports.LyraApiClient = void 0;
const vscode = require("vscode");
const http = require("http");
const https = require("https");
const url = require("url");
const fs = require("fs");
const path = require("path");
class LyraApiClient {
    static getBaseUrl() {
        const config = vscode.workspace.getConfiguration('lyra');
        let baseUrl = config.get('backendUrl', 'http://127.0.0.1:8000');
        return baseUrl.replace(/\/+$/, '');
    }
    static getApiKey() {
        const config = vscode.workspace.getConfiguration('lyra');
        return (config.get('apiKey') || 'lyra_demo_client_100').trim();
    }
    static request(endpoint, method = 'GET', bodyData) {
        return new Promise((resolve, reject) => {
            const baseUrl = this.getBaseUrl();
            const targetUrl = new url.URL(`${baseUrl}${endpoint}`);
            const isHttps = targetUrl.protocol === 'https:';
            const client = isHttps ? https : http;
            const payload = bodyData ? JSON.stringify(bodyData) : null;
            const options = {
                hostname: targetUrl.hostname,
                port: targetUrl.port || (isHttps ? 443 : 80),
                path: `${targetUrl.pathname}${targetUrl.search}`,
                method: method,
                headers: {
                    'Content-Type': 'application/json',
                    'X-API-Key': this.getApiKey(),
                    ...(payload ? { 'Content-Length': Buffer.byteLength(payload) } : {})
                },
                timeout: 10000
            };
            const req = client.request(options, (res) => {
                let raw = '';
                res.on('data', (chunk) => { raw += chunk; });
                res.on('end', () => {
                    if (res.statusCode && res.statusCode >= 200 && res.statusCode < 300) {
                        try {
                            const parsed = JSON.parse(raw);
                            resolve(parsed);
                        }
                        catch (e) {
                            resolve(raw);
                        }
                    }
                    else {
                        reject(new Error(`HTTP ${res.statusCode}: ${raw}`));
                    }
                });
            });
            req.on('error', (err) => {
                reject(new Error(`Connection to Lyra backend (${baseUrl}) failed: ${err.message}`));
            });
            req.on('timeout', () => {
                req.destroy();
                reject(new Error(`Request to ${endpoint} timed out.`));
            });
            if (payload) {
                req.write(payload);
            }
            req.end();
        });
    }
    static async getDevices() {
        return this.request('/api/devices');
    }
    static async getModels() {
        return this.request('/api/models');
    }
    static async getJobs() {
        return this.request('/api/jobs');
    }
    static async validateDataset(datasetPath) {
        return this.request('/api/dataset/validate', 'POST', { dataset_path: datasetPath });
    }
    static async createSampleDataset() {
        return this.request('/api/dataset/sample', 'POST');
    }
    static async startTraining(params) {
        return this.request('/api/train/start', 'POST', params);
    }
    static async cancelTraining(jobId) {
        return this.request(`/api/train/cancel/${jobId}`, 'POST');
    }
    static async runInference(params) {
        // Submit via form-urlencoded or JSON
        const baseUrl = this.getBaseUrl();
        const targetUrl = new url.URL(`${baseUrl}/api/inference/run`);
        const isHttps = targetUrl.protocol === 'https:';
        const client = isHttps ? https : http;
        const postData = new url.URLSearchParams({
            image_path: params.image_path,
            model_path: params.model_path || 'yolov8n-obb.pt',
            conf: String(params.conf ?? 0.25),
            iou: String(params.iou ?? 0.45),
            device: params.device || 'auto'
        }).toString();
        return new Promise((resolve, reject) => {
            const options = {
                hostname: targetUrl.hostname,
                port: targetUrl.port || (isHttps ? 443 : 80),
                path: targetUrl.pathname,
                method: 'POST',
                headers: {
                    'Content-Type': 'application/x-www-form-urlencoded',
                    'X-API-Key': this.getApiKey(),
                    'Content-Length': Buffer.byteLength(postData)
                },
                timeout: 30000
            };
            const req = client.request(options, (res) => {
                let raw = '';
                res.on('data', (c) => { raw += c; });
                res.on('end', () => {
                    try {
                        resolve(JSON.parse(raw));
                    }
                    catch (e) {
                        reject(new Error(`Failed to parse response: ${raw}`));
                    }
                });
            });
            req.on('error', (err) => reject(err));
            req.write(postData);
            req.end();
        });
    }
    static async getAuthStatus() {
        return this.request('/api/auth/status');
    }
    static uploadModelFile(filePath) {
        return new Promise((resolve, reject) => {
            const baseUrl = this.getBaseUrl();
            let targetUrl;
            try {
                targetUrl = new url.URL(`${baseUrl}/api/models/upload`);
            }
            catch (e) {
                reject(new Error(`Invalid backend URL: ${baseUrl}`));
                return;
            }
            if (!fs.existsSync(filePath)) {
                reject(new Error(`Model file not found: ${filePath}`));
                return;
            }
            const stat = fs.statSync(filePath);
            const filename = path.basename(filePath);
            const boundary = '----LyraModelBoundary' + Date.now().toString(16);
            const headerPart = Buffer.from(`--${boundary}\r\n` +
                `Content-Disposition: form-data; name="model"; filename="${filename}"\r\n` +
                `Content-Type: application/octet-stream\r\n\r\n`, 'utf-8');
            const footerPart = Buffer.from(`\r\n--${boundary}--\r\n`, 'utf-8');
            const totalLength = headerPart.length + stat.size + footerPart.length;
            const isHttps = targetUrl.protocol === 'https:';
            const client = isHttps ? https : http;
            const req = client.request({
                hostname: targetUrl.hostname,
                port: targetUrl.port || (isHttps ? 443 : 80),
                path: `${targetUrl.pathname}${targetUrl.search}`,
                method: 'POST',
                headers: {
                    'Content-Type': `multipart/form-data; boundary=${boundary}`,
                    'Content-Length': totalLength,
                    'X-API-Key': this.getApiKey()
                },
                timeout: 120000
            }, (res) => {
                let raw = '';
                res.on('data', (chunk) => { raw += chunk; });
                res.on('end', () => {
                    let parsed = {};
                    try {
                        parsed = JSON.parse(raw);
                    }
                    catch (e) { }
                    if (res.statusCode && res.statusCode >= 200 && res.statusCode < 300) {
                        resolve(parsed);
                    }
                    else {
                        const err = new Error(parsed.error || `HTTP ${res.statusCode}: ${raw}`);
                        err.isModelError = Boolean(res.statusCode && res.statusCode >= 400 && res.statusCode < 500);
                        reject(err);
                    }
                });
            });
            req.on('error', (err) => {
                reject(new Error(`Connection to Lyra backend (${baseUrl}) failed: ${err.message}`));
            });
            req.on('timeout', () => {
                req.destroy();
                reject(new Error('Model upload timed out.'));
            });
            req.write(headerPart);
            const stream = fs.createReadStream(filePath);
            stream.on('error', (err) => {
                req.destroy();
                reject(err);
            });
            stream.on('end', () => {
                req.write(footerPart);
                req.end();
            });
            stream.pipe(req, { end: false });
        });
    }
}
exports.LyraApiClient = LyraApiClient;
//# sourceMappingURL=apiClient.js.map
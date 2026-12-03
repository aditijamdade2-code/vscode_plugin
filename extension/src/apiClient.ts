import * as vscode from 'vscode';
import * as http from 'http';
import * as https from 'https';
import * as url from 'url';
import * as fs from 'fs';
import * as path from 'path';

export interface DeviceInfo {
  cuda_available: boolean;
  device_count: number;
  active_device: string;
  recommended_batch_size: number;
  devices: Array<{
    index: number;
    id: string;
    name: string;
    total_memory_gb: number | null;
    type: string;
  }>;
  torch_version: string;
  mode: string;
}

export interface ModelItem {
  id: string;
  name: string;
  type: string;
  task: string;
  path: string;
  source: string;
}

export interface JobRecord {
  id: string;
  status: string;
  task: string;
  model_name: string;
  dataset_yaml: string;
  epochs: number;
  current_epoch: number;
  batch_size: number;
  device: string;
  device_info: string;
  progress: number;
  metrics: {
    box_loss?: number;
    cls_loss?: number;
    dfl_loss?: number;
    mAP50?: number;
    mAP50_95?: number;
  };
  best_model_path?: string;
  logs: string[];
  created_at: number;
}

export class LyraApiClient {
  public static getBaseUrl(): string {
    const config = vscode.workspace.getConfiguration('lyra');
    let baseUrl = config.get<string>('backendUrl', 'http://127.0.0.1:8000');
    return baseUrl.replace(/\/+$/, '');
  }

  public static getApiKey(): string {
    const config = vscode.workspace.getConfiguration('lyra');
    return (config.get<string>('apiKey') || 'lyra_demo_client_100').trim();
  }

  private static request<T>(endpoint: string, method: string = 'GET', bodyData?: any): Promise<T> {
    return new Promise((resolve, reject) => {
      const baseUrl = this.getBaseUrl();
      const targetUrl = new url.URL(`${baseUrl}${endpoint}`);
      const isHttps = targetUrl.protocol === 'https:';
      const client = isHttps ? https : http;

      const payload = bodyData ? JSON.stringify(bodyData) : null;
      const options: http.RequestOptions = {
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
              resolve(parsed as T);
            } catch (e) {
              resolve(raw as unknown as T);
            }
          } else {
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

  public static async getDevices(): Promise<DeviceInfo> {
    return this.request<DeviceInfo>('/api/devices');
  }

  public static async getModels(): Promise<ModelItem[]> {
    return this.request<ModelItem[]>('/api/models');
  }

  public static async getJobs(): Promise<JobRecord[]> {
    return this.request<JobRecord[]>('/api/jobs');
  }

  public static async validateDataset(datasetPath: string): Promise<any> {
    return this.request('/api/dataset/validate', 'POST', { dataset_path: datasetPath });
  }

  public static async createSampleDataset(): Promise<any> {
    return this.request('/api/dataset/sample', 'POST');
  }

  public static async startTraining(params: {
    dataset_yaml: string;
    model_name?: string;
    epochs?: number;
    batch_size?: number;
    imgsz?: number;
    device?: string;
    simulate_fast?: boolean;
  }): Promise<any> {
    return this.request('/api/train/start', 'POST', params);
  }

  public static async cancelTraining(jobId: string): Promise<any> {
    return this.request(`/api/train/cancel/${jobId}`, 'POST');
  }

  public static async runInference(params: {
    image_path: string;
    model_path?: string;
    conf?: number;
    iou?: number;
    device?: string;
  }): Promise<any> {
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
      const options: http.RequestOptions = {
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
          } catch (e) {
            reject(new Error(`Failed to parse response: ${raw}`));
          }
        });
      });

      req.on('error', (err) => reject(err));
      req.write(postData);
      req.end();
    });
  }

  public static async getAuthStatus(): Promise<any> {
    return this.request('/api/auth/status');
  }

  public static uploadModelFile(filePath: string): Promise<any> {
    return new Promise((resolve, reject) => {
      const baseUrl = this.getBaseUrl();
      let targetUrl: url.URL;
      try {
        targetUrl = new url.URL(`${baseUrl}/api/models/upload`);
      } catch (e: any) {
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
      const headerPart = Buffer.from(
        `--${boundary}\r\n` +
        `Content-Disposition: form-data; name="model"; filename="${filename}"\r\n` +
        `Content-Type: application/octet-stream\r\n\r\n`,
        'utf-8'
      );
      const footerPart = Buffer.from(`\r\n--${boundary}--\r\n`, 'utf-8');
      const totalLength = headerPart.length + stat.size + footerPart.length;

      const isHttps = targetUrl.protocol === 'https:';
      const client = isHttps ? https : http;
      const req = client.request(
        {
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
        },
        (res) => {
          let raw = '';
          res.on('data', (chunk) => { raw += chunk; });
          res.on('end', () => {
            let parsed: any = {};
            try { parsed = JSON.parse(raw); } catch (e) {}
            if (res.statusCode && res.statusCode >= 200 && res.statusCode < 300) {
              resolve(parsed);
            } else {
              const err: any = new Error(parsed.error || `HTTP ${res.statusCode}: ${raw}`);
              err.isModelError = Boolean(res.statusCode && res.statusCode >= 400 && res.statusCode < 500);
              reject(err);
            }
          });
        }
      );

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

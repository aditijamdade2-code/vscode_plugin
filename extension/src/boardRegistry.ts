import * as http from 'http';
import * as https from 'https';
import * as fs from 'fs';
import * as path from 'path';

export interface BoardProfile {
  id: string;
  name: string;
  arch: string;
  defaultIp: string;
  defaultPort: number;
  formats: Array<{ value: string; label: string }>;
  comingSoon?: boolean;
}

export const BOARD_REGISTRY: BoardProfile[] = [
  {
    id: 'jetson-orin-nano',
    name: 'NVIDIA Jetson Orin Nano',
    arch: 'arm64',
    defaultIp: '192.168.55.1',
    defaultPort: 8090,
    formats: [
      { value: 'pt', label: 'PyTorch (.pt) - Fast Deploy' },
      { value: 'onnx', label: 'ONNX (.onnx)' },
      { value: 'engine', label: 'TensorRT FP16 (.engine) - Fastest on Jetson' }
    ]
  },
  {
    id: 'jetson-agx-orin',
    name: 'NVIDIA Jetson AGX Orin',
    arch: 'arm64',
    defaultIp: '192.168.55.1',
    defaultPort: 8090,
    formats: [
      { value: 'pt', label: 'PyTorch (.pt)' },
      { value: 'onnx', label: 'ONNX (.onnx)' },
      { value: 'engine', label: 'TensorRT FP16 (.engine)' }
    ]
  },
  {
    id: 'raspberry-pi-5',
    name: 'Raspberry Pi 5 / 4 (AI Kit)',
    arch: 'arm64',
    defaultIp: 'raspberrypi.local',
    defaultPort: 8090,
    formats: [
      { value: 'pt', label: 'PyTorch (.pt)' },
      { value: 'onnx', label: 'ONNX (.onnx) - Recommended' },
      { value: 'zip', label: 'Bundle (.zip)' }
    ]
  }
];

function formatBoardNetworkError(err: any, host: string, port: number): { error: string; suggestion: string; fix_cmd: string } {
  const code = err?.code || '';
  if (code === 'ECONNREFUSED') {
    return {
      error: `Connection refused by ${host}:${port}.`,
      suggestion: 'Jetson is connected to your laptop, but jetson_agent.py is not running on port 8090. Run this on the Jetson:',
      fix_cmd: `ssh jetson@${host} "pip3 install flask flask-cors ultralytics opencv-python 'numpy<2.0' && python3 jetson_agent.py"`
    };
  }
  if (code === 'ETIMEDOUT' || code === 'EHOSTUNREACH' || code === 'ENETUNREACH') {
    return {
      error: `Board unreachable at ${host}:${port} (${code}).`,
      suggestion: 'Check USB-C data cable (192.168.55.1) or confirm Jetson power and LAN IP:',
      fix_cmd: `ping ${host}`
    };
  }
  return {
    error: err?.message || `Board request failed (${host}:${port}).`,
    suggestion: 'Verify board IP, port 8090, and start jetson_agent.py on the Jetson:',
    fix_cmd: `python3 jetson_agent.py`
  };
}

function httpJsonRequest(
  host: string,
  port: number,
  endpoint: string,
  method: 'GET' | 'POST',
  body?: any,
  timeoutMs: number = 10000
): Promise<any> {
  return new Promise((resolve, reject) => {
    const payload = body !== undefined ? JSON.stringify(body) : null;
    const req = http.request(
      {
        hostname: host,
        port,
        path: endpoint,
        method,
        timeout: timeoutMs,
        headers: payload
          ? { 'Content-Type': 'application/json', 'Content-Length': Buffer.byteLength(payload) }
          : undefined
      },
      (res) => {
        const chunks: Buffer[] = [];
        res.on('data', (c) => chunks.push(c));
        res.on('end', () => {
          const raw = Buffer.concat(chunks).toString('utf-8');
          let parsed: any = {};
          try {
            parsed = JSON.parse(raw);
          } catch {
            parsed = { error: raw || `HTTP ${res.statusCode}` };
          }
          if (res.statusCode && res.statusCode >= 200 && res.statusCode < 300) {
            resolve(parsed);
          } else {
            reject(parsed);
          }
        });
      }
    );

    req.on('timeout', () => {
      req.destroy(Object.assign(new Error('Request timed out'), { code: 'ETIMEDOUT' }));
    });
    req.on('error', (err) => {
      reject(formatBoardNetworkError(err, host, port));
    });

    if (payload) req.write(payload);
    req.end();
  });
}

function downloadBufferFromUrl(targetUrl: string, apiKey?: string): Promise<Buffer> {
  return new Promise((resolve, reject) => {
    const parsed = new URL(targetUrl);
    const transport = parsed.protocol === 'https:' ? https : http;
    const req = transport.get(
      {
        hostname: parsed.hostname,
        port: parsed.port || (parsed.protocol === 'https:' ? 443 : 80),
        path: parsed.pathname + parsed.search,
        headers: apiKey ? { 'X-API-Key': apiKey } : undefined,
        timeout: 60000
      },
      (res) => {
        if (res.statusCode && res.statusCode >= 400) {
          reject(new Error(`Failed to fetch model from backend (HTTP ${res.statusCode})`));
          return;
        }
        const chunks: Buffer[] = [];
        res.on('data', (c) => chunks.push(c));
        res.on('end', () => resolve(Buffer.concat(chunks)));
      }
    );
    req.on('error', reject);
  });
}

function postMultipartModelToBoard(
  host: string,
  port: number,
  fileName: string,
  fileBuf: Buffer,
  targetFormat: string
): Promise<any> {
  return new Promise((resolve, reject) => {
    const boundary = '----LyraBoardDeploy' + Date.now().toString(16);
    const part1 = Buffer.from(
      `--${boundary}\r\nContent-Disposition: form-data; name="format"\r\n\r\n${targetFormat}\r\n` +
      `--${boundary}\r\nContent-Disposition: form-data; name="model"; filename="${fileName}"\r\nContent-Type: application/octet-stream\r\n\r\n`,
      'utf-8'
    );
    const tail = Buffer.from(`\r\n--${boundary}--\r\n`, 'utf-8');
    const totalLen = part1.length + fileBuf.length + tail.length;

    const req = http.request(
      {
        hostname: host,
        port,
        path: '/board/deploy',
        method: 'POST',
        timeout: 300000,
        headers: {
          'Content-Type': `multipart/form-data; boundary=${boundary}`,
          'Content-Length': totalLen
        }
      },
      (res) => {
        const chunks: Buffer[] = [];
        res.on('data', (c) => chunks.push(c));
        res.on('end', () => {
          const raw = Buffer.concat(chunks).toString('utf-8');
          let parsed: any = {};
          try {
            parsed = JSON.parse(raw);
          } catch {
            parsed = { error: raw || `HTTP ${res.statusCode}` };
          }
          if (res.statusCode && res.statusCode >= 200 && res.statusCode < 300) {
            resolve(parsed);
          } else {
            reject(parsed);
          }
        });
      }
    );

    req.on('timeout', () => {
      req.destroy(Object.assign(new Error('Board deploy timed out'), { code: 'ETIMEDOUT' }));
    });
    req.on('error', (err) => reject(formatBoardNetworkError(err, host, port)));

    req.write(part1);
    req.write(fileBuf);
    req.write(tail);
    req.end();
  });
}

export async function probeBoard(host: string, port: number) {
  return httpJsonRequest(host, port, '/board/health', 'GET', undefined, 5000);
}

export async function fetchBoardTelemetry(host: string, port: number) {
  return httpJsonRequest(host, port, '/board/telemetry', 'GET', undefined, 5000);
}

export async function deployModelToBoard(opts: {
  host: string;
  port: number;
  format: string;
  localFilePath?: string;
  backendBaseUrl?: string;
  backendApiKey?: string;
  backendModelPath?: string;
  fileName?: string;
  fileBase64?: string;
}) {
  let fileBuf: Buffer;
  let finalName = opts.fileName || 'model.pt';

  if (opts.fileBase64) {
    const rawB64 = opts.fileBase64.includes(',') ? opts.fileBase64.split(',')[1] : opts.fileBase64;
    fileBuf = Buffer.from(rawB64, 'base64');
  } else if (opts.localFilePath && fs.existsSync(opts.localFilePath)) {
    fileBuf = fs.readFileSync(opts.localFilePath);
    finalName = path.basename(opts.localFilePath);
  } else if (opts.backendBaseUrl && opts.backendModelPath) {
    const cleanName = path.basename(opts.backendModelPath);
    finalName = cleanName;
    const dlUrl = `${opts.backendBaseUrl.replace(/\/+$/, '')}/api/models/download/${encodeURIComponent(cleanName)}`;
    fileBuf = await downloadBufferFromUrl(dlUrl, opts.backendApiKey);
  } else {
    throw { error: 'No model selected to deploy.', suggestion: 'Select a trained model or upload a .pt file first.' };
  }

  return postMultipartModelToBoard(opts.host, opts.port, finalName, fileBuf, opts.format || 'pt');
}

export async function runBoardInference(
  host: string,
  port: number,
  imageBase64: string,
  conf: number,
  imgsz: number,
  extra?: { audioBase64?: string; prompt?: string }
) {
  return httpJsonRequest(
    host,
    port,
    '/board/infer',
    'POST',
    {
      image_base64: imageBase64 || undefined,
      audio_base64: extra?.audioBase64 || undefined,
      prompt: extra?.prompt || undefined,
      conf,
      imgsz
    },
    60000
  );
}

export async function runBoardBenchmark(host: string, port: number, runs: number = 25, imgsz: number = 640) {
  return httpJsonRequest(host, port, '/board/benchmark', 'POST', { runs, imgsz }, 120000);
}


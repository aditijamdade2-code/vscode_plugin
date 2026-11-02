import urllib.request, json, os

base = 'http://127.0.0.1:8000'
model_name = 'trained_job_cpu_1793606327_700.pt'
sample_imgs = os.listdir(os.path.join('backend', 'static', 'samples'))
test_img = os.path.abspath(os.path.join('backend', 'static', 'samples', sample_imgs[0]))

fields = {
    'model_name': model_name,
    'model_path': model_name,
    'image_path': test_img,
    'conf': '0.25',
    'imgsz': '640'
}

boundary = '----WebKitFormBoundary7MA4YWxkTrZu0gW'
parts = []
for k, v in fields.items():
    parts.append(f'--{boundary}\r\nContent-Disposition: form-data; name="{k}"\r\n\r\n{v}\r\n'.encode('utf-8'))
parts.append(f'--{boundary}--\r\n'.encode('utf-8'))
payload = b''.join(parts)

req = urllib.request.Request(f'{base}/run_image_inference', data=payload, headers={
    'Content-Type': f'multipart/form-data; boundary={boundary}'
})

try:
    resp = urllib.request.urlopen(req)
    data = json.loads(resp.read().decode())
    print('SUCCESS:', data.get('success'), 'model_used:', data.get('model_used'), 'detections:', data.get('detections_count'), 'latency:', data.get('latency_ms'))
except urllib.error.HTTPError as e:
    print('HTTP ERROR:', e.code, e.read().decode())
except Exception as e:
    print('ERROR:', e)

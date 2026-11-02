import os
import json
import asyncio
import webbrowser
import threading
from pathlib import Path
from typing import Dict, Any, Optional

from fastapi import FastAPI, UploadFile, File, Form, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from fastapi.responses import JSONResponse, StreamingResponse, FileResponse
from pydantic import BaseModel

from app.core.config import HOST, PORT, CORS_ORIGINS, UPLOADS_DIR, DATASETS_DIR, STATIC_DIR, BACKEND_ROOT
from app.core.compute import get_compute_info, get_compute_device_info
from app.services.dataset_service import DatasetService
from app.services.yolo_service import yolo_training_manager
from app.services.inference_service import InferenceService

OUTPUT_DIR = STATIC_DIR / "outputs"
OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

app = FastAPI(
    title="Lyra AI Platform",
    description="Backend API for YOLOv8-OBB Training, Label Studio Ingestion, and Inference",
    version="1.0.0"
)

# CORS
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Static file serving
app.mount("/api/artifacts", StaticFiles(directory=str(UPLOADS_DIR)), name="artifacts")
if STATIC_DIR.exists():
    app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")

# Request Models
class ValidateDatasetRequest(BaseModel):
    dataset_path: str

class StartTrainingRequest(BaseModel):
    dataset_yaml: str
    model_name: str = "yolov8n-obb.pt"
    epochs: int = 100
    batch_size: int = 16
    imgsz: int = 640
    device: str = "cpu"
    simulate_fast: bool = False

class InferenceRequest(BaseModel):
    image_path: Optional[str] = None
    model_path: str = "yolov8n-obb.pt"
    conf: float = 0.25
    iou: float = 0.45
    device: str = "cpu"

class ChatRequest(BaseModel):
    prompt: str
    code: Optional[str] = None

# Auto-open browser popup on startup
@app.on_event("startup")
def open_browser_popup():
    def _open():
        import time
        time.sleep(1.2)
        try:
            target_url = f"http://127.0.0.1:{PORT}"
            print(f"[Lyra AI] Popping up web interface at {target_url} ...")
            webbrowser.open(target_url)
        except Exception:
            pass
    threading.Thread(target=_open, daemon=True).start()

@app.get("/")
def root():
    index_file = STATIC_DIR / "index.html"
    if index_file.exists():
        return FileResponse(str(index_file))
    return {
        "service": "Lyra AI Platform",
        "status": "online",
        "docs_url": "/docs",
        "dashboard_url": "/dashboard"
    }

@app.get("/api/health")
def health():
    return {"status": "ok", "system": get_compute_info()}

@app.get("/api/devices")
def get_devices():
    return get_compute_device_info()

@app.get("/api/models")
def get_models():
    return InferenceService.list_available_models()

@app.get("/api/samples")
def list_samples():
    samples_dir = STATIC_DIR / "samples"
    samples = []
    if samples_dir.exists():
        for f in samples_dir.glob("*.jpg"):
            samples.append({
                "id": f.stem,
                "name": f.stem.replace("sample_", "").capitalize(),
                "url": f"/static/samples/{f.name}",
                "server_path": str(f.resolve())
            })
    return samples

@app.post("/api/dataset/validate")
def validate_dataset(req: ValidateDatasetRequest):
    result = DatasetService.validate_dataset(req.dataset_path)
    return result

@app.post("/api/dataset/sample")
def create_sample_dataset():
    sample_dir = DATASETS_DIR / "demo_obb_dataset"
    result = DatasetService.create_sample_obb_dataset(sample_dir)
    return result

@app.get("/api/jobs")
def get_jobs():
    return yolo_training_manager.list_jobs()

@app.post("/api/train/start")
def start_training(req: StartTrainingRequest):
    result = yolo_training_manager.start_training(
        dataset_yaml=req.dataset_yaml,
        model_name=req.model_name,
        epochs=req.epochs,
        batch_size=req.batch_size,
        imgsz=req.imgsz,
        device="cpu",
        simulate_fast=req.simulate_fast
    )
    if not result.get("success"):
        raise HTTPException(status_code=400, detail=result.get("error"))
    return result

@app.get("/api/train/status/{job_id}")
def get_training_status(job_id: str):
    job = yolo_training_manager.get_job(job_id)
    if not job:
        raise HTTPException(status_code=404, detail=f"Job {job_id} not found")
    return job

@app.post("/api/train/cancel/{job_id}")
def cancel_training(job_id: str):
    result = yolo_training_manager.cancel_training(job_id)
    return result

@app.get("/api/train/stream/{job_id}")
async def stream_training_progress(job_id: str):
    job = yolo_training_manager.get_job(job_id)
    if not job:
        raise HTTPException(status_code=404, detail=f"Job {job_id} not found")

    queue = asyncio.Queue()
    yolo_training_manager.register_subscriber(job_id, queue)

    async def event_generator():
        try:
            yield f"data: {json.dumps({'type': 'init', 'data': job})}\n\n"
            while True:
                try:
                    event = await asyncio.wait_for(queue.get(), timeout=20.0)
                    yield f"data: {json.dumps(event)}\n\n"
                    if event.get("type") in ["completed", "error"]:
                        break
                except asyncio.TimeoutError:
                    yield f": keepalive\n\n"
        finally:
            yolo_training_manager.remove_subscriber(job_id, queue)

    return StreamingResponse(event_generator(), media_type="text/event-stream")

@app.post("/api/inference/run")
async def run_inference(
    file: Optional[UploadFile] = File(None),
    image_path: Optional[str] = Form(None),
    model_path: str = Form("yolov8n-obb.pt"),
    conf: float = Form(0.25),
    iou: float = Form(0.45),
    device: str = Form("cpu")
):
    target_img_path = None
    if file:
        dest = UPLOADS_DIR / f"upload_{file.filename}"
        with open(dest, "wb") as buffer:
            content = await file.read()
            buffer.write(content)
        target_img_path = str(dest)
    elif image_path:
        target_img_path = image_path
    else:
        raise HTTPException(status_code=400, detail="Either 'file' or 'image_path' must be provided.")

    result = InferenceService.run_obb_inference(
        image_path=target_img_path,
        model_path=model_path,
        conf=conf,
        iou=iou,
        device="cpu"
    )
    return result

# ---------------- ARENESHA AI LABS INFERENCE ENDPOINTS ----------------
OUTPUT_DIR = STATIC_DIR / "outputs"
OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
app.mount("/static/outputs", StaticFiles(directory=str(OUTPUT_DIR)), name="outputs")

# Global webcam state
webcam_model = None
webcam_camera = None
webcam_streaming = False

@app.post("/run_image_inference")
async def run_image_inference(
    model: Optional[UploadFile] = File(None),
    image: Optional[UploadFile] = File(None),
    model_path: Optional[str] = Form(None),
    image_path: Optional[str] = Form(None)
):
    import cv2
    import uuid
    from ultralytics import YOLO

    # Resolve model file or path
    resolved_model = None
    if model:
        dest_model = OUTPUT_DIR / model.filename
        with open(dest_model, "wb") as f:
            content = await model.read()
            f.write(content)
        resolved_model = str(dest_model)
    elif model_path and os.path.exists(model_path):
        resolved_model = model_path
    elif os.path.exists("yolov8n-obb.pt"):
        resolved_model = "yolov8n-obb.pt"
    else:
        raise HTTPException(status_code=400, detail="Model file or path missing")

    # Resolve image file or path
    resolved_image = None
    if image:
        dest_image = OUTPUT_DIR / image.filename
        with open(dest_image, "wb") as f:
            content = await image.read()
            f.write(content)
        resolved_image = str(dest_image)
    elif image_path and os.path.exists(image_path):
        resolved_image = image_path
    else:
        raise HTTPException(status_code=400, detail="Image file or path missing")

    yolo = YOLO(resolved_model)
    results = yolo(resolved_image)

    output_name = f"result_{uuid.uuid4().hex}.jpg"
    out_file = OUTPUT_DIR / output_name

    annotated = results[0].plot(labels=True, conf=True)
    cv2.imwrite(str(out_file), annotated)

    # Format detections for rich UI and VS Code visualizer
    detections = []
    if hasattr(results[0], 'obb') and results[0].obb is not None and len(results[0].obb) > 0:
        names = results[0].names
        confs = results[0].obb.conf.cpu().numpy()
        clss = results[0].obb.cls.cpu().numpy()
        pts = results[0].obb.xyxyxyxy.cpu().numpy()
        for i in range(len(confs)):
            detections.append({
                "class_name": names.get(int(clss[i]), f"class_{int(clss[i])}"),
                "confidence": round(float(confs[i]), 4),
                "polygon_pixels": [round(float(p), 2) for pt in pts[i] for p in pt]
            })

    return {
        "success": True,
        "result_image": f"/static/outputs/{output_name}",
        "annotated_image_url": f"/static/outputs/{output_name}",
        "detections_count": len(detections),
        "detections": detections
    }

def generate_webcam_frames():
    global webcam_camera, webcam_model, webcam_streaming
    import cv2
    while webcam_streaming:
        if webcam_camera is None:
            break
        success, frame = webcam_camera.read()
        if not success:
            break
        if webcam_model is not None:
            results = webcam_model(frame)
            annotated = results[0].plot(labels=True, conf=True)
        else:
            annotated = frame

        _, buffer = cv2.imencode(".jpg", annotated)
        frame_bytes = buffer.tobytes()
        yield (
            b"--frame\r\n"
            b"Content-Type: image/jpeg\r\n\r\n" + frame_bytes + b"\r\n"
        )

@app.post("/start_webcam")
async def start_webcam(
    model: Optional[UploadFile] = File(None),
    model_path: Optional[str] = Form(None)
):
    global webcam_model, webcam_camera, webcam_streaming
    import cv2
    from ultralytics import YOLO

    resolved_model = None
    if model:
        dest_model = OUTPUT_DIR / model.filename
        with open(dest_model, "wb") as f:
            content = await model.read()
            f.write(content)
        resolved_model = str(dest_model)
    elif model_path and os.path.exists(model_path):
        resolved_model = model_path
    elif os.path.exists("yolov8n-obb.pt"):
        resolved_model = "yolov8n-obb.pt"
    else:
        raise HTTPException(status_code=400, detail="Model missing")

    webcam_model = YOLO(resolved_model)
    webcam_camera = cv2.VideoCapture(0)

    if not webcam_camera.isOpened():
        raise HTTPException(status_code=500, detail="Webcam not accessible")

    webcam_streaming = True
    return {"status": "Webcam started"}

@app.get("/video_feed")
def video_feed():
    return StreamingResponse(
        generate_webcam_frames(),
        media_type="multipart/x-mixed-replace; boundary=frame"
    )

@app.post("/stop_webcam")
def stop_webcam():
    global webcam_streaming, webcam_camera
    webcam_streaming = False
    if webcam_camera:
        webcam_camera.release()
        webcam_camera = None
    return {"status": "Webcam stopped"}

@app.get("/arenesha")
def get_arenesha_workshop():
    templates_dir = BACKEND_ROOT / "templates" / "index.html"
    if templates_dir.exists():
        return FileResponse(str(templates_dir))
    return FileResponse(str(STATIC_DIR / "index.html"))

@app.get("/dashboard")
def get_dashboard():
    index_file = STATIC_DIR / "index.html"
    if index_file.exists():
        return FileResponse(str(index_file))
    return JSONResponse({"message": "Dashboard UI active on root /"})

if __name__ == "__main__":
    import uvicorn
    uvicorn.run("app.main:app", host=HOST, port=PORT, reload=False)

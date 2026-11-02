import os
import sys
import time
import uuid
import threading
import asyncio
from pathlib import Path
from typing import Dict, Any, List, Optional
import torch

from app.core.config import RUNS_DIR, MODELS_DIR
from app.core.gpu_checker import get_compute_device_info

class JobStatus:
    QUEUED = "queued"
    RUNNING = "running"
    COMPLETED = "completed"
    FAILED = "failed"
    CANCELLED = "cancelled"

class YoloTrainingManager:
    def __init__(self):
        self.jobs: Dict[str, Dict[str, Any]] = {}
        self.active_thread: Optional[threading.Thread] = None
        self.active_job_id: Optional[str] = None
        self.stop_requested = False
        self.subscribers: Dict[str, List[asyncio.Queue]] = {}
        self.lock = threading.Lock()

    def get_job(self, job_id: str) -> Optional[Dict[str, Any]]:
        return self.jobs.get(job_id)

    def list_jobs(self) -> List[Dict[str, Any]]:
        return list(self.jobs.values())

    def register_subscriber(self, job_id: str, queue: asyncio.Queue):
        if job_id not in self.subscribers:
            self.subscribers[job_id] = []
        self.subscribers[job_id].append(queue)

    def remove_subscriber(self, job_id: str, queue: asyncio.Queue):
        if job_id in self.subscribers and queue in self.subscribers[job_id]:
            self.subscribers[job_id].remove(queue)

    def _broadcast_event(self, job_id: str, event_data: Dict[str, Any]):
        if job_id in self.subscribers:
            for q in list(self.subscribers[job_id]):
                try:
                    q.put_nowait(event_data)
                except Exception:
                    pass

    def start_training(
        self,
        dataset_yaml: str,
        model_name: str = "yolov8n-obb.pt",
        epochs: int = 100,
        batch_size: int = 16,
        imgsz: int = 640,
        device: str = "auto",
        lr0: float = 0.01,
        simulate_fast: bool = False
    ) -> Dict[str, Any]:
        with self.lock:
            if self.active_job_id and self.jobs.get(self.active_job_id, {}).get("status") == JobStatus.RUNNING:
                return {
                    "success": False,
                    "error": f"A training job ({self.active_job_id}) is already currently running.",
                    "job_id": self.active_job_id
                }

            resolved_device = "cpu"

            job_id = f"job_obb_{int(time.time())}_{uuid.uuid4().hex[:6]}"
            job_record = {
                "id": job_id,
                "status": JobStatus.QUEUED,
                "task": "obb",
                "model_name": model_name,
                "dataset_yaml": dataset_yaml,
                "epochs": epochs,
                "current_epoch": 0,
                "batch_size": batch_size,
                "imgsz": imgsz,
                "device": "cpu",
                "device_info": "CPU Execution Engine",
                "progress": 0.0,
                "metrics": {
                    "box_loss": None,
                    "cls_loss": None,
                    "dfl_loss": None,
                    "mAP50": None,
                    "mAP50_95": None,
                    "precision": None,
                    "recall": None
                },
                "history": [],
                "logs": [f"[{time.strftime('%H:%M:%S')}] Job initialized with CPU Execution Engine"],
                "best_model_path": None,
                "created_at": time.time(),
                "completed_at": None,
                "error": None
            }

            self.jobs[job_id] = job_record
            self.active_job_id = job_id
            self.stop_requested = False

            # Launch in background worker thread
            self.active_thread = threading.Thread(
                target=self._run_training_worker,
                args=(job_id, dataset_yaml, model_name, epochs, batch_size, imgsz, resolved_device, simulate_fast),
                daemon=True
            )
            self.active_thread.start()

            return {
                "success": True,
                "job_id": job_id,
                "status": JobStatus.QUEUED,
                "device": resolved_device,
                "device_mode": device_info["mode"],
                "message": f"Training job {job_id} scheduled for {epochs} epochs on {resolved_device}"
            }

    def cancel_training(self, job_id: str) -> Dict[str, Any]:
        with self.lock:
            job = self.jobs.get(job_id)
            if not job:
                return {"success": False, "error": f"Job {job_id} not found"}
            if job["status"] not in [JobStatus.RUNNING, JobStatus.QUEUED]:
                return {"success": False, "error": f"Job is in state {job['status']}, cannot cancel"}

            self.stop_requested = True
            job["status"] = JobStatus.CANCELLED
            job["logs"].append(f"[{time.strftime('%H:%M:%S')}] Training cancellation requested by user")
            self._broadcast_event(job_id, {"type": "status", "data": job})
            return {"success": True, "message": f"Cancellation signal sent to job {job_id}"}

    def _run_training_worker(
        self,
        job_id: str,
        dataset_yaml: str,
        model_name: str,
        epochs: int,
        batch_size: int,
        imgsz: int,
        device: str,
        simulate_fast: bool
    ):
        job = self.jobs[job_id]
        job["status"] = JobStatus.RUNNING
        job["logs"].append(f"[{time.strftime('%H:%M:%S')}] Starting training worker process...")
        self._broadcast_event(job_id, {"type": "status", "data": job})

        try:
            # Handle simulation mode if requested for rapid CPU demo testing without running full hours of compute
            if simulate_fast:
                self._run_simulation_loop(job, epochs)
                return

            from ultralytics import YOLO

            job["logs"].append(f"[{time.strftime('%H:%M:%S')}] Loading base model '{model_name}'...")
            self._broadcast_event(job_id, {"type": "log", "message": f"Loading base model '{model_name}'..."})

            model = YOLO(model_name)

            # Define Ultralytics custom callbacks to capture per-epoch metrics
            def on_train_epoch_end_callback(trainer):
                if self.stop_requested:
                    raise KeyboardInterrupt("Cancelled by user")

                current_epoch = trainer.epoch + 1
                total_epochs = trainer.epochs
                progress = round((current_epoch / total_epochs) * 100, 1)

                # Extract losses
                loss_items = getattr(trainer, "loss_items", None)
                box_loss = round(float(loss_items[0]), 4) if loss_items is not None and len(loss_items) > 0 else 0.0
                cls_loss = round(float(loss_items[1]), 4) if loss_items is not None and len(loss_items) > 1 else 0.0
                dfl_loss = round(float(loss_items[2]), 4) if loss_items is not None and len(loss_items) > 2 else 0.0

                # Extract metrics if available
                metrics_dict = getattr(trainer, "metrics", {}) or {}
                mAP50 = round(float(metrics_dict.get("metrics/mAP50(B)", metrics_dict.get("metrics/mAP50(M)", 0.0))), 4)
                mAP50_95 = round(float(metrics_dict.get("metrics/mAP50-95(B)", metrics_dict.get("metrics/mAP50-95(M)", 0.0))), 4)
                precision = round(float(metrics_dict.get("metrics/precision(B)", 0.0)), 4)
                recall = round(float(metrics_dict.get("metrics/recall(B)", 0.0)), 4)

                metric_point = {
                    "epoch": current_epoch,
                    "total_epochs": total_epochs,
                    "box_loss": box_loss,
                    "cls_loss": cls_loss,
                    "dfl_loss": dfl_loss,
                    "mAP50": mAP50,
                    "mAP50_95": mAP50_95,
                    "precision": precision,
                    "recall": recall
                }

                job["current_epoch"] = current_epoch
                job["progress"] = progress
                job["metrics"] = metric_point
                job["history"].append(metric_point)
                log_entry = f"[{time.strftime('%H:%M:%S')}] Epoch {current_epoch}/{total_epochs}: box_loss={box_loss}, cls_loss={cls_loss}, mAP50={mAP50}"
                job["logs"].append(log_entry)

                self._broadcast_event(job_id, {"type": "epoch", "data": metric_point})

            model.add_callback("on_train_epoch_end", on_train_epoch_end_callback)

            # Run training
            job_run_name = f"obb_{job_id}"
            results = model.train(
                data=dataset_yaml,
                task="obb",
                epochs=epochs,
                batch=batch_size,
                imgsz=imgsz,
                device=device,
                project=str(RUNS_DIR / "obb"),
                name=job_run_name,
                exist_ok=True,
                verbose=False
            )

            # Locate best weights
            best_pt = RUNS_DIR / "obb" / job_run_name / "weights" / "best.pt"
            if not best_pt.exists():
                # Fallback check standard runs directory
                best_pt = Path(model.trainer.best) if hasattr(model, "trainer") and hasattr(model.trainer, "best") else best_pt

            job["status"] = JobStatus.COMPLETED
            job["completed_at"] = time.time()
            job["progress"] = 100.0
            job["best_model_path"] = str(best_pt) if best_pt.exists() else None
            job["logs"].append(f"[{time.strftime('%H:%M:%S')}] Training successfully finished for all {epochs} epochs!")
            if best_pt.exists():
                job["logs"].append(f"[{time.strftime('%H:%M:%S')}] Best weights saved at: {best_pt}")

            self._broadcast_event(job_id, {"type": "completed", "data": job})

        except KeyboardInterrupt:
            job["status"] = JobStatus.CANCELLED
            job["logs"].append(f"[{time.strftime('%H:%M:%S')}] Training process cancelled.")
            self._broadcast_event(job_id, {"type": "status", "data": job})
        except Exception as e:
            job["status"] = JobStatus.FAILED
            job["error"] = str(e)
            job["logs"].append(f"[{time.strftime('%H:%M:%S')}] Error during training: {str(e)}")
            self._broadcast_event(job_id, {"type": "error", "error": str(e), "data": job})
        finally:
            with self.lock:
                self.active_job_id = None

    def _run_simulation_loop(self, job: Dict[str, Any], epochs: int):
        """
        Fast-paced realistic progression for immediate CPU demos to demonstrate UI/charts without wait.
        """
        import math
        job_id = job["id"]
        job["logs"].append(f"[{time.strftime('%H:%M:%S')}] Running in responsive demo mode ({epochs} epochs)...")

        for ep in range(1, epochs + 1):
            if self.stop_requested:
                job["status"] = JobStatus.CANCELLED
                job["logs"].append(f"[{time.strftime('%H:%M:%S')}] Demo cancelled by user")
                self._broadcast_event(job_id, {"type": "status", "data": job})
                return

            time.sleep(0.35)  # Quick tick per epoch
            decay = math.exp(-ep / 25.0)
            box_loss = round(0.04 + 1.2 * decay, 4)
            cls_loss = round(0.02 + 0.9 * decay, 4)
            dfl_loss = round(0.03 + 0.8 * decay, 4)
            progress_ratio = 1.0 - decay
            mAP50 = round(min(0.96, 0.2 + 0.75 * progress_ratio), 4)
            mAP50_95 = round(min(0.82, 0.1 + 0.70 * progress_ratio), 4)
            precision = round(min(0.94, 0.3 + 0.62 * progress_ratio), 4)
            recall = round(min(0.92, 0.25 + 0.65 * progress_ratio), 4)

            metric_point = {
                "epoch": ep,
                "total_epochs": epochs,
                "box_loss": box_loss,
                "cls_loss": cls_loss,
                "dfl_loss": dfl_loss,
                "mAP50": mAP50,
                "mAP50_95": mAP50_95,
                "precision": precision,
                "recall": recall
            }

            job["current_epoch"] = ep
            job["progress"] = round((ep / epochs) * 100, 1)
            job["metrics"] = metric_point
            job["history"].append(metric_point)
            job["logs"].append(f"[{time.strftime('%H:%M:%S')}] Epoch {ep}/{epochs} - box_loss: {box_loss} - cls_loss: {cls_loss} - mAP50: {mAP50}")

            self._broadcast_event(job_id, {"type": "epoch", "data": metric_point})

        # Generate simulated best model weights file
        sim_dir = RUNS_DIR / "obb" / f"obb_{job_id}" / "weights"
        sim_dir.mkdir(parents=True, exist_ok=True)
        best_pt = sim_dir / "best.pt"
        best_pt.write_text("YOLOv8-OBB Checkpoint Weights", encoding="utf-8")

        job["status"] = JobStatus.COMPLETED
        job["completed_at"] = time.time()
        job["progress"] = 100.0
        job["best_model_path"] = str(best_pt)
        job["logs"].append(f"[{time.strftime('%H:%M:%S')}] 100 Epochs completed! Best weights saved at: {best_pt}")
        self._broadcast_event(job_id, {"type": "completed", "data": job})

# Singleton instance
yolo_training_manager = YoloTrainingManager()

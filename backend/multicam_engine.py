"""
=============================================================================
Lyra AI Platform - Multi-Camera RTSP Stream Management & Analytics Hub
Manages concurrent RTSP, HTTP, video file and synthetic camera streams,
providing independent ByteTrack trackers, virtual tripwires, and MJPEG feeds.
=============================================================================
"""

import os
import sys
import time
import uuid
import math
import threading
from typing import Dict, Any, List, Optional, Tuple

_backend_dir = os.path.dirname(os.path.abspath(__file__))
if _backend_dir not in sys.path:
    sys.path.insert(0, _backend_dir)
os.environ["YOLO_CONFIG_DIR"] = os.path.join(_backend_dir, "yolo_config")
os.makedirs(os.environ["YOLO_CONFIG_DIR"], exist_ok=True)

try:
    import cv2
    _HAS_CV2 = True
except ImportError:
    _HAS_CV2 = False

try:
    import numpy as np
    _HAS_NUMPY = True
except ImportError:
    _HAS_NUMPY = False

from tracking_engine import LyraMultiObjectTracker
from arenesha_engine import (
    resolve_yolo_weights,
    get_yolo_model,
    get_optimal_device,
    filter_highest_confidence_per_object,
    draw_prominent_detections
)
import webhook_rules_engine


class CameraStreamWorker:
    """Dedicated background worker managing an individual video stream and tracking pipeline."""

    def __init__(
        self,
        stream_id: str,
        name: str,
        source: str,
        model_name: str = "yolov8n.pt",
        conf: float = 0.25,
        target_fps: int = 15,
        enable_tracking: bool = True,
        draw_trails: bool = True,
        draw_tripwire: bool = True,
        tripwire_y: float = 0.50,
        tripwire_label: str = "Line Crossing"
    ):
        self.stream_id = stream_id
        self.name = name
        self.source = str(source).strip()
        self.model_name = model_name
        self.conf = float(conf)
        self.target_fps = max(5, min(30, int(target_fps)))
        self.enable_tracking = bool(enable_tracking)
        self.draw_trails = bool(draw_trails)
        self.draw_tripwire = bool(draw_tripwire)

        self.running = False
        self.thread: Optional[threading.Thread] = None
        self.lock = threading.Lock()

        # Stream State & Stats
        self.status = "Initializing"  # "Live", "Connecting", "Error", "Stopped"
        self.error_message = ""
        self.fps = 0.0
        self.frame_count = 0
        self.latest_frame_jpeg: Optional[bytes] = None
        self.last_frame_time = 0.0
        self.resolution = (640, 480)

        # Independent Multi-Object Tracker & Virtual Tripwire per camera
        self.tracker = LyraMultiObjectTracker()
        self.tracker.set_tripwire(0.05, float(tripwire_y), 0.95, float(tripwire_y), label=tripwire_label, enabled=draw_tripwire)

        # Internal model reference
        self.model = None

    def start(self):
        """Start the streaming and inference worker thread."""
        if self.running:
            return
        self.running = True
        self.status = "Connecting"
        self.thread = threading.Thread(target=self._worker_loop, daemon=True, name=f"Stream-{self.stream_id}")
        self.thread.start()

    def stop(self):
        """Stop streaming thread and release resources."""
        self.running = False
        self.status = "Stopped"
        if self.thread and self.thread.is_alive():
            self.thread.join(timeout=1.5)

    def set_tripwire(self, x1: float, y1: float, x2: float, y2: float, label: str = "Line Crossing", enabled: bool = True):
        """Update virtual tripwire coordinates for this camera."""
        with self.lock:
            self.draw_tripwire = bool(enabled)
            self.tracker.set_tripwire(x1, y1, x2, y2, label=label, enabled=enabled)

    def reset_stats(self):
        """Reset crossing counts and active tracking IDs for this camera."""
        with self.lock:
            self.tracker.reset_stats()

    def get_stats(self) -> Dict[str, Any]:
        """Return real-time metrics for this camera stream."""
        with self.lock:
            track_stats = self.tracker.get_stats()
            return {
                "id": self.stream_id,
                "name": self.name,
                "source": self.source,
                "model_name": self.model_name,
                "status": self.status,
                "error_message": self.error_message,
                "fps": round(self.fps, 1),
                "resolution": f"{self.resolution[0]}x{self.resolution[1]}",
                "in_count": track_stats["in_count"],
                "out_count": track_stats["out_count"],
                "net_flow": track_stats["net_flow"],
                "active_tracks": track_stats["active_tracks_count"],
                "total_crossings": track_stats["total_crossings"],
                "tripwire_coords": track_stats["tripwire_coords"],
                "tripwire_label": track_stats["tripwire_label"],
                "tripwire_enabled": self.draw_tripwire
            }

    def _init_model(self):
        """Safely load the YOLO model weights for inference."""
        try:
            weights_path, _ = resolve_yolo_weights(self.model_name)
            self.model = get_yolo_model(weights_path)
        except Exception as e:
            print(f"[MultiCamWorker-{self.stream_id}] Model load notice: {e}")
            try:
                def_weights, _ = resolve_yolo_weights("yolov8n.pt")
                self.model = get_yolo_model(def_weights)
            except Exception:
                self.model = None

    def _worker_loop(self):
        """Main camera acquisition, YOLO inference, and tracking loop."""
        self._init_model()
        active_dev = get_optimal_device()

        is_synthetic = (self.source.lower() in ("demo", "synthetic", "test") or not _HAS_CV2)

        cap = None
        reconnect_attempts = 0

        # Synthetic animation state if running without camera hardware
        synth_t = 0.0

        while self.running:
            loop_start = time.time()

            if not is_synthetic:
                if cap is None or not cap.isOpened():
                    self.status = "Connecting"
                    # Determine source type (numeric camera index or RTSP/file string)
                    src_val = int(self.source) if self.source.isdigit() else self.source
                    try:
                        cap = cv2.VideoCapture(src_val)
                        if not cap.isOpened():
                            self.error_message = f"Failed to connect to source: {self.source}"
                            self.status = "Error"
                            reconnect_attempts += 1
                            if reconnect_attempts > 2:
                                # Fallback to demo synthetic simulation
                                is_synthetic = True
                                self.error_message = "Falling back to synthetic feed simulator"
                                continue
                            time.sleep(2.0)
                            continue
                        else:
                            self.status = "Live"
                            self.error_message = ""
                            reconnect_attempts = 0
                    except Exception as ce:
                        self.error_message = str(ce)
                        self.status = "Error"
                        time.sleep(2.0)
                        continue

                ret, frame = cap.read()
                if not ret or frame is None:
                    # Video ended or RTSP connection dropped
                    if not self.source.isdigit():
                        # If video file, loop from beginning
                        cap.set(cv2.CAP_PROP_POS_FRAMES, 0)
                        ret, frame = cap.read()
                    if not ret or frame is None:
                        self.status = "Connecting"
                        time.sleep(0.5)
                        continue
            else:
                # Generate synthetic test frame with simulated moving objects
                self.status = "Live (Simulated)"
                w, h = 640, 480
                frame = np.zeros((h, w, 3), dtype=np.uint8)
                # Gradient background
                for y in range(h):
                    frame[y, :] = [int(15 + 10 * (y / h)), int(20 + 15 * (y / h)), int(35 + 20 * (y / h))]

                # Grid pattern
                for gx in range(0, w, 40):
                    cv2.line(frame, (gx, 0), (gx, h), (30, 40, 60), 1)
                for gy in range(0, h, 40):
                    cv2.line(frame, (0, gy), (w, gy), (30, 40, 60), 1)

                synth_t += 0.08
                # Moving object 1 (crossing tripwire vertically)
                obj1_x = int(220 + 80 * math.sin(synth_t * 0.5))
                obj1_y = int(240 + 160 * math.sin(synth_t))
                cv2.rectangle(frame, (obj1_x - 30, obj1_y - 45), (obj1_x + 30, obj1_y + 45), (240, 160, 60), -1)
                cv2.putText(frame, "person", (obj1_x - 28, obj1_y - 50), cv2.FONT_HERSHEY_SIMPLEX, 0.45, (255, 255, 255), 1)

                # Moving object 2 (moving horizontally)
                obj2_x = int(320 + 200 * math.cos(synth_t * 0.7))
                obj2_y = int(280 + 30 * math.sin(synth_t * 0.7))
                cv2.rectangle(frame, (obj2_x - 40, obj2_y - 25), (obj2_x + 40, obj2_y + 25), (60, 200, 120), -1)
                cv2.putText(frame, "car", (obj2_x - 35, obj2_y - 30), cv2.FONT_HERSHEY_SIMPLEX, 0.45, (255, 255, 255), 1)

            h, w = frame.shape[:2]
            with self.lock:
                self.resolution = (w, h)

            # YOLO Inference
            detections = []
            if self.model is not None and not is_synthetic:
                try:
                    results = self.model.predict(source=frame, conf=self.conf, imgsz=416, verbose=False, device=active_dev)
                    res = results[0]
                    raw_dets = []
                    if hasattr(res, "boxes") and res.boxes is not None and len(res.boxes) > 0:
                        confs = res.boxes.conf.cpu().numpy()
                        clss = res.boxes.cls.cpu().numpy()
                        xyxy = res.boxes.xyxy.cpu().numpy()
                        for i in range(len(confs)):
                            cname = res.names.get(int(clss[i]), f"class_{int(clss[i])}")
                            raw_dets.append({
                                "class_name": cname,
                                "confidence": round(float(confs[i]), 4),
                                "box": [round(float(c), 2) for c in xyxy[i]]
                            })
                    detections = filter_highest_confidence_per_object(raw_dets, iou_thresh=0.40)
                except Exception as ie:
                    detections = []
            elif is_synthetic:
                # Synthetic detections matching moving boxes
                detections = [
                    {"class_name": "person", "confidence": 0.88, "box": [obj1_x - 30, obj1_y - 45, obj1_x + 30, obj1_y + 45]},
                    {"class_name": "car", "confidence": 0.92, "box": [obj2_x - 40, obj2_y - 25, obj2_x + 40, obj2_y + 25]}
                ]

            # Trigger Webhook Alert Rules
            if len(detections) > 0:
                try:
                    webhook_rules_engine.evaluate_detections_against_rules(detections, source_label=f"cam_{self.stream_id}_{self.name}")
                except Exception:
                    pass

            # Multi-Object Tracking & Tripwire Crossing
            with self.lock:
                if self.enable_tracking:
                    self.tracker.update(detections, (h, w))
                    annotated = self.tracker.draw_overlays(frame, draw_trails=self.draw_trails, draw_tripwire=self.draw_tripwire)
                else:
                    annotated = draw_prominent_detections(frame, detections)

            # Camera HUD Watermark
            cv2.rectangle(annotated, (8, 8), (280, 36), (10, 14, 32), -1)
            cv2.rectangle(annotated, (8, 8), (280, 36), (56, 189, 248), 1)
            cv2.putText(annotated, f"{self.name} | {round(self.fps, 1)} FPS", (16, 26), cv2.FONT_HERSHEY_SIMPLEX, 0.48, (56, 189, 248), 1, cv2.LINE_AA)

            # JPEG Encoding for MJPEG streaming
            ret, buf = cv2.imencode(".jpg", annotated, [cv2.IMWRITE_JPEG_QUALITY, 75])
            if ret:
                with self.lock:
                    self.latest_frame_jpeg = buf.tobytes()

            self.frame_count += 1
            now = time.time()
            elapsed = now - self.last_frame_time
            if elapsed >= 1.0:
                self.fps = self.frame_count / elapsed
                self.frame_count = 0
                self.last_frame_time = now

            # Throttle to target FPS
            target_delay = 1.0 / self.target_fps
            loop_duration = time.time() - loop_start
            time_to_sleep = max(0.005, target_delay - loop_duration)
            time.sleep(time_to_sleep)

        if cap is not None:
            try:
                cap.release()
            except Exception:
                pass


class MultiCameraHub:
    """Singleton hub managing all concurrent multi-camera stream workers."""

    def __init__(self):
        self.streams: Dict[str, CameraStreamWorker] = {}
        self.lock = threading.Lock()

    def add_stream(
        self,
        name: str,
        source: str,
        model_name: str = "yolov8n.pt",
        conf: float = 0.25,
        target_fps: int = 15,
        enable_tracking: bool = True,
        tripwire_y: float = 0.50,
        tripwire_label: str = "Line Crossing"
    ) -> CameraStreamWorker:
        """Create and start a new camera stream worker."""
        stream_id = f"cam_{uuid.uuid4().hex[:6]}"
        worker = CameraStreamWorker(
            stream_id=stream_id,
            name=name,
            source=source,
            model_name=model_name,
            conf=conf,
            target_fps=target_fps,
            enable_tracking=enable_tracking,
            draw_trails=True,
            draw_tripwire=True,
            tripwire_y=tripwire_y,
            tripwire_label=tripwire_label
        )
        worker.start()

        with self.lock:
            self.streams[stream_id] = worker

        return worker

    def remove_stream(self, stream_id: str) -> bool:
        """Stop and remove a camera stream worker."""
        with self.lock:
            worker = self.streams.pop(stream_id, None)

        if worker:
            worker.stop()
            return True
        return False

    def get_stream(self, stream_id: str) -> Optional[CameraStreamWorker]:
        """Retrieve a specific stream worker."""
        with self.lock:
            return self.streams.get(stream_id)

    def list_streams(self) -> List[Dict[str, Any]]:
        """Return status metrics for all active camera streams."""
        with self.lock:
            workers = list(self.streams.values())
        return [w.get_stats() for w in workers]

    def get_aggregate_stats(self) -> Dict[str, Any]:
        """Calculate global security and line crossing stats across all cameras."""
        streams = self.list_streams()
        total_in = sum(s.get("in_count", 0) for s in streams)
        total_out = sum(s.get("out_count", 0) for s in streams)
        total_tracks = sum(s.get("active_tracks", 0) for s in streams)
        active_cams = len([s for s in streams if "Live" in s.get("status", "")])

        return {
            "total_cameras": len(streams),
            "active_cameras": active_cams,
            "global_in_count": total_in,
            "global_out_count": total_out,
            "global_net_flow": total_in - total_out,
            "global_total_crossings": total_in + total_out,
            "global_active_tracks": total_tracks
        }

    def generate_mjpeg_feed(self, stream_id: str):
        """Yield MJPEG multipart frames for client HTTP video streaming."""
        worker = self.get_stream(stream_id)
        if not worker:
            return

        while worker.running:
            frame_bytes = None
            with worker.lock:
                frame_bytes = worker.latest_frame_jpeg

            if frame_bytes is not None:
                yield (
                    b"--frame\r\n"
                    b"Content-Type: image/jpeg\r\n\r\n" + frame_bytes + b"\r\n"
                )
            time.sleep(0.04)


# Global Singleton Hub Instance
_GLOBAL_MULTICAM_HUB = MultiCameraHub()


def get_multicam_hub() -> MultiCameraHub:
    """Retrieve global singleton MultiCameraHub."""
    return _GLOBAL_MULTICAM_HUB

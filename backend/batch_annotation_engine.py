"""
=============================================================================
Lyra AI Platform - High-Throughput Batch Processing & AI Auto-Annotation Engine
Automates high-throughput YOLO inference across raw image collections,
generates normalized YOLO/OBB annotations, creates partitioned train/val/test
datasets with data.yaml, and compiles Active Learning review queues.
=============================================================================
"""

import os
import sys
import time
import uuid
import shutil
import zipfile
import threading
from pathlib import Path
from typing import Dict, Any, List, Optional, Tuple

_backend_dir = os.path.dirname(os.path.abspath(__file__))
if _backend_dir not in sys.path:
    sys.path.insert(0, _backend_dir)
os.environ["YOLO_CONFIG_DIR"] = os.path.join(_backend_dir, "yolo_config")
os.makedirs(os.environ["YOLO_CONFIG_DIR"], exist_ok=True)

try:
    import torchvision_patch
    torchvision_patch.ensure_torchvision_ready()
except Exception:
    pass

try:
    import yaml
    _HAS_YAML = True
except ImportError:
    _HAS_YAML = False

try:
    from PIL import Image
    _HAS_PIL = True
except ImportError:
    _HAS_PIL = False

try:
    from ultralytics import YOLO
    _HAS_ULTRALYTICS = True
except ImportError:
    _HAS_ULTRALYTICS = False

# Global jobs registry
_BATCH_JOBS: Dict[str, Dict[str, Any]] = {}
_JOBS_LOCK = threading.Lock()

BASE_DIR = Path(__file__).resolve().parent
DATASETS_OUTPUT_DIR = BASE_DIR / "data" / "datasets" / "auto_annotated"
DATASETS_OUTPUT_DIR.mkdir(parents=True, exist_ok=True)


def _safe_extract(zip_path: str, target_dir: str) -> List[str]:
    """Safely extract images from a zip file avoiding path traversal vulnerabilities."""
    extracted_images = []
    valid_exts = {".jpg", ".jpeg", ".png", ".webp", ".bmp", ".tif", ".tiff"}
    with zipfile.ZipFile(zip_path, "r") as zf:
        for member in zf.infolist():
            filename = member.filename
            if ".." in filename or filename.startswith("/") or filename.startswith("\\"):
                continue
            ext = os.path.splitext(filename)[1].lower()
            if ext in valid_exts:
                dest = os.path.join(target_dir, os.path.basename(filename))
                with zf.open(member) as src, open(dest, "wb") as dst:
                    shutil.copyfileobj(src, dst)
                extracted_images.append(dest)
    return extracted_images


def _find_image_files(directory: str) -> List[str]:
    """Recursively search for supported image files."""
    valid_exts = {".jpg", ".jpeg", ".png", ".webp", ".bmp", ".tif", ".tiff"}
    image_paths = []
    p = Path(directory)
    if not p.exists():
        return []
    for root, _, files in os.walk(p):
        for f in files:
            ext = os.path.splitext(f)[1].lower()
            if ext in valid_exts:
                image_paths.append(os.path.join(root, f))
    return sorted(image_paths)


def _batch_worker(job_id: str):
    """Background worker executing batch inference and dataset generation."""
    with _JOBS_LOCK:
        job = _BATCH_JOBS.get(job_id)
    if not job:
        return

    job["status"] = "running"
    job["started_at"] = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
    start_time = time.time()

    try:
        source_input = job["source_input"]
        model_weights = job["model_weights"]
        conf_thresh = job["conf_thresh"]
        iou_thresh = job["iou_thresh"]
        train_ratio = job["train_ratio"]
        val_ratio = job["val_ratio"]
        test_ratio = job["test_ratio"]
        active_learning = job["active_learning"]
        custom_classes = job.get("custom_classes", None)

        job_dir = DATASETS_OUTPUT_DIR / job_id
        job_dir.mkdir(parents=True, exist_ok=True)
        raw_images_dir = job_dir / "raw_inputs"
        raw_images_dir.mkdir(exist_ok=True)

        # Collect images
        image_files = []
        if os.path.isfile(source_input):
            if zipfile.is_zipfile(source_input):
                image_files = _safe_extract(source_input, str(raw_images_dir))
            else:
                ext = os.path.splitext(source_input)[1].lower()
                if ext in {".jpg", ".jpeg", ".png", ".webp", ".bmp"}:
                    dest = str(raw_images_dir / os.path.basename(source_input))
                    shutil.copy2(source_input, dest)
                    image_files = [dest]
        elif os.path.isdir(source_input):
            image_files = _find_image_files(source_input)

        if not image_files:
            raise ValueError(f"No valid image files found at: {source_input}")

        job["total_images"] = len(image_files)

        # Load YOLO model
        if not _HAS_ULTRALYTICS:
            raise RuntimeError("Ultralytics library is not installed in the Python environment.")

        # Resolve weights path
        weights_candidate = Path(model_weights)
        if not weights_candidate.exists():
            backend_candidate = BASE_DIR / model_weights
            if backend_candidate.exists():
                weights_candidate = backend_candidate
            else:
                # Default to yolov8n.pt
                weights_candidate = BASE_DIR / "yolov8n.pt"

        model = YOLO(str(weights_candidate))
        class_names = model.names if hasattr(model, "names") and model.names else {}
        if isinstance(class_names, list):
            class_names = {i: name for i, name in enumerate(class_names)}

        # Setup dataset folder structure
        splits = ["train", "val", "test"]
        for s in splits:
            (job_dir / "images" / s).mkdir(parents=True, exist_ok=True)
            (job_dir / "labels" / s).mkdir(parents=True, exist_ok=True)

        # Partition images
        n_total = len(image_files)
        n_train = int(n_total * train_ratio)
        n_val = int(n_total * val_ratio)
        # Remaining goes to test
        train_files = image_files[:n_train]
        val_files = image_files[n_train:n_train + n_val]
        test_files = image_files[n_train + n_val:]

        split_assignments = {}
        for f in train_files:
            split_assignments[f] = "train"
        for f in val_files:
            split_assignments[f] = "val"
        for f in test_files:
            split_assignments[f] = "test"

        # Counters
        class_counts = {}
        box_sizes = {"small": 0, "medium": 0, "large": 0}
        total_detections = 0
        review_queue = []

        # Run inference in batch loop
        for idx, img_path in enumerate(image_files):
            # Check for cancellation
            if job.get("status") == "cancelled":
                break

            target_split = split_assignments.get(img_path, "train")
            dest_img_name = f"{idx:05d}_{Path(img_path).name}"
            dest_img_path = job_dir / "images" / target_split / dest_img_name
            shutil.copy2(img_path, str(dest_img_path))

            label_filename = f"{Path(dest_img_name).stem}.txt"
            label_path = job_dir / "labels" / target_split / label_filename

            # Inference
            results = model.predict(
                source=img_path,
                conf=conf_thresh,
                iou=iou_thresh,
                verbose=False
            )

            lines_to_write = []
            img_detection_count = 0
            lowest_conf_in_img = 1.0

            if results and len(results) > 0:
                res = results[0]
                is_obb = hasattr(res, "obb") and res.obb is not None and len(res.obb) > 0

                if is_obb:
                    # OBB annotations: class_id, x1, y1, x2, y2, x3, y3, x4, y4 (normalized)
                    for poly, conf, cls_id in zip(res.obb.xyxyxyxyn.cpu().numpy(), res.obb.conf.cpu().numpy(), res.obb.cls.cpu().numpy()):
                        cls_idx = int(cls_id)
                        c_name = class_names.get(cls_idx, f"class_{cls_idx}")
                        class_counts[c_name] = class_counts.get(c_name, 0) + 1
                        total_detections += 1
                        img_detection_count += 1
                        lowest_conf_in_img = min(lowest_conf_in_img, float(conf))

                        flat_poly = " ".join([f"{coord:.6f}" for point in poly for coord in point])
                        lines_to_write.append(f"{cls_idx} {flat_poly}")
                elif hasattr(res, "boxes") and res.boxes is not None and len(res.boxes) > 0:
                    # Standard 2D Bounding Boxes: class_id, x_center, y_center, width, height (normalized)
                    boxes = res.boxes
                    for box in boxes:
                        cls_idx = int(box.cls.cpu().item())
                        c_name = class_names.get(cls_idx, f"class_{cls_idx}")
                        conf = float(box.conf.cpu().item())
                        class_counts[c_name] = class_counts.get(c_name, 0) + 1
                        total_detections += 1
                        img_detection_count += 1
                        lowest_conf_in_img = min(lowest_conf_in_img, conf)

                        # Normalized xywh
                        xywhn = box.xywhn.cpu().numpy()[0]
                        xc, yc, w, h = xywhn[0], xywhn[1], xywhn[2], xywhn[3]

                        # Calculate relative area for size categorizer
                        area = w * h
                        if area < 0.05:
                            box_sizes["small"] += 1
                        elif area < 0.25:
                            box_sizes["medium"] += 1
                        else:
                            box_sizes["large"] += 1

                        lines_to_write.append(f"{cls_idx} {xc:.6f} {yc:.6f} {w:.6f} {h:.6f}")

            # Write label file
            with open(label_path, "w", encoding="utf-8") as lf:
                for line in lines_to_write:
                    lf.write(line + "\n")

            # Active learning check
            if active_learning:
                # Flag if image had 0 detections or borderline confidence
                if img_detection_count == 0 or (lowest_conf_in_img < (conf_thresh + 0.12)):
                    review_queue.append({
                        "image_name": dest_img_name,
                        "split": target_split,
                        "detections": img_detection_count,
                        "min_confidence": round(lowest_conf_in_img, 3) if img_detection_count > 0 else 0.0,
                        "reason": "zero_detections" if img_detection_count == 0 else "borderline_confidence"
                    })

            # Update progress
            elapsed = time.time() - start_time
            processed = idx + 1
            fps = round(processed / max(elapsed, 0.001), 2)
            progress = round((processed / n_total) * 100, 1)

            with _JOBS_LOCK:
                job["processed_images"] = processed
                job["progress"] = progress
                job["total_detections"] = total_detections
                job["class_counts"] = dict(class_counts)
                job["box_sizes"] = dict(box_sizes)
                job["active_learning_review_count"] = len(review_queue)
                job["fps"] = fps
                job["elapsed_seconds"] = round(elapsed, 1)

        # Generate data.yaml
        yaml_content = {
            "path": str(job_dir.as_posix()),
            "train": "images/train",
            "val": "images/val",
            "test": "images/test" if len(test_files) > 0 else "images/val",
            "names": {int(k): str(v) for k, v in class_names.items()}
        }
        yaml_path = job_dir / "data.yaml"
        with open(yaml_path, "w", encoding="utf-8") as yf:
            if _HAS_YAML:
                yaml.dump(yaml_content, yf, default_flow_style=False, sort_keys=False)
            else:
                # Fallback manual YAML formatting
                yf.write(f"path: {job_dir.as_posix()}\n")
                yf.write("train: images/train\n")
                yf.write("val: images/val\n")
                yf.write(f"test: {'images/test' if len(test_files) > 0 else 'images/val'}\n")
                yf.write("names:\n")
                for k, v in class_names.items():
                    yf.write(f"  {k}: {v}\n")

        # Save review queue JSON
        import json
        review_path = job_dir / "active_learning_review.json"
        with open(review_path, "w", encoding="utf-8") as rf:
            json.dump({
                "job_id": job_id,
                "total_flagged": len(review_queue),
                "items": review_queue[:150]
            }, rf, indent=2)

        # Create zip bundle for 1-click download
        zip_filename = f"dataset_{job_id[:8]}.zip"
        zip_out_path = job_dir / zip_filename
        with zipfile.ZipFile(zip_out_path, "w", zipfile.ZIP_DEFLATED) as zf:
            # Add data.yaml
            zf.write(yaml_path, arcname="data.yaml")
            zf.write(review_path, arcname="active_learning_review.json")
            # Add images and labels
            for split_name in splits:
                for img_p in (job_dir / "images" / split_name).glob("*.*"):
                    zf.write(img_p, arcname=f"images/{split_name}/{img_p.name}")
                for lbl_p in (job_dir / "labels" / split_name).glob("*.txt"):
                    zf.write(lbl_p, arcname=f"labels/{split_name}/{lbl_p.name}")

        with _JOBS_LOCK:
            job["status"] = "completed"
            job["progress"] = 100.0
            job["dataset_dir"] = str(job_dir)
            job["data_yaml"] = str(yaml_path)
            job["zip_path"] = str(zip_out_path)
            job["zip_name"] = zip_filename
            job["zip_size_mb"] = round(os.path.getsize(zip_out_path) / (1024 * 1024), 2)
            job["active_learning_review"] = review_queue[:50]
            job["completed_at"] = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())

    except Exception as e:
        with _JOBS_LOCK:
            job["status"] = "failed"
            job["error"] = str(e)


def start_batch_annotation(
    source_input: str,
    model_weights: str = "yolov8n.pt",
    conf_thresh: float = 0.35,
    iou_thresh: float = 0.50,
    train_ratio: float = 0.70,
    val_ratio: float = 0.20,
    test_ratio: float = 0.10,
    active_learning: bool = True,
    custom_classes: Optional[List[str]] = None,
    job_name: Optional[str] = None
) -> Dict[str, Any]:
    """Initialize and trigger an asynchronous batch auto-annotation pipeline."""
    job_id = f"batch_{uuid.uuid4().hex[:12]}"
    job_record = {
        "job_id": job_id,
        "name": job_name or f"Batch Job {time.strftime('%Y-%m-%d %H:%M')}",
        "status": "pending",
        "progress": 0.0,
        "source_input": str(source_input),
        "model_weights": model_weights,
        "conf_thresh": float(conf_thresh),
        "iou_thresh": float(iou_thresh),
        "train_ratio": float(train_ratio),
        "val_ratio": float(val_ratio),
        "test_ratio": float(test_ratio),
        "active_learning": bool(active_learning),
        "custom_classes": custom_classes,
        "total_images": 0,
        "processed_images": 0,
        "total_detections": 0,
        "class_counts": {},
        "box_sizes": {"small": 0, "medium": 0, "large": 0},
        "active_learning_review_count": 0,
        "active_learning_review": [],
        "fps": 0.0,
        "elapsed_seconds": 0.0,
        "dataset_dir": None,
        "data_yaml": None,
        "zip_path": None,
        "zip_name": None,
        "zip_size_mb": 0.0,
        "error": None,
        "created_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "started_at": None,
        "completed_at": None
    }

    with _JOBS_LOCK:
        _BATCH_JOBS[job_id] = job_record

    # Spawn thread
    thread = threading.Thread(target=_batch_worker, args=(job_id,), daemon=True)
    thread.start()

    return job_record


def get_job_status(job_id: str) -> Optional[Dict[str, Any]]:
    """Retrieve the current execution state of a batch annotation job."""
    with _JOBS_LOCK:
        job = _BATCH_JOBS.get(job_id)
        if job:
            return dict(job)

    # Check disk fallback
    candidate_dir = DATASETS_OUTPUT_DIR / job_id
    if candidate_dir.exists() and (candidate_dir / "data.yaml").exists():
        zip_files = list(candidate_dir.glob("*.zip"))
        zip_p = str(zip_files[0]) if zip_files else None
        return {
            "job_id": job_id,
            "name": f"Dataset {job_id}",
            "status": "completed",
            "progress": 100.0,
            "dataset_dir": str(candidate_dir),
            "data_yaml": str(candidate_dir / "data.yaml"),
            "zip_path": zip_p,
            "zip_name": Path(zip_p).name if zip_p else None,
            "zip_size_mb": round(os.path.getsize(zip_p) / (1024 * 1024), 2) if zip_p and os.path.exists(zip_p) else 0.0,
            "total_images": len(list((candidate_dir / "images").rglob("*.*"))),
            "total_detections": 0,
            "class_counts": {},
            "active_learning_review_count": 0,
            "fps": 0.0,
            "elapsed_seconds": 0.0,
            "created_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(candidate_dir.stat().st_ctime)),
            "completed_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(candidate_dir.stat().st_mtime))
        }
    return None


def list_jobs(limit: int = 25) -> List[Dict[str, Any]]:
    """List all recent batch annotation jobs ordered by creation."""
    with _JOBS_LOCK:
        jobs = list(_BATCH_JOBS.values())
    seen_ids = {j["job_id"] for j in jobs}

    # Discover jobs from disk
    if DATASETS_OUTPUT_DIR.exists():
        for d in DATASETS_OUTPUT_DIR.iterdir():
            if d.is_dir() and d.name.startswith("batch_") and d.name not in seen_ids:
                if (d / "data.yaml").exists():
                    zip_files = list(d.glob("*.zip"))
                    zip_p = str(zip_files[0]) if zip_files else None
                    jobs.append({
                        "job_id": d.name,
                        "name": f"Dataset {d.name[:10]}",
                        "status": "completed",
                        "progress": 100.0,
                        "dataset_dir": str(d),
                        "data_yaml": str(d / "data.yaml"),
                        "zip_path": zip_p,
                        "zip_name": Path(zip_p).name if zip_p else None,
                        "zip_size_mb": round(os.path.getsize(zip_p) / (1024 * 1024), 2) if zip_p and os.path.exists(zip_p) else 0.0,
                        "total_images": len(list((d / "images").rglob("*.*"))),
                        "total_detections": 0,
                        "class_counts": {},
                        "active_learning_review_count": 0,
                        "fps": 0.0,
                        "elapsed_seconds": 0.0,
                        "created_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(d.stat().st_ctime)),
                        "completed_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(d.stat().st_mtime))
                    })

    jobs.sort(key=lambda j: j.get("created_at", ""), reverse=True)
    return jobs[:limit]


def cancel_job(job_id: str) -> bool:
    """Request early cancellation of an active batch job."""
    with _JOBS_LOCK:
        job = _BATCH_JOBS.get(job_id)
        if job and job.get("status") in ("pending", "running"):
            job["status"] = "cancelled"
            return True
        return False


def copy_dataset_to_training(job_id: str, target_name: Optional[str] = None) -> Dict[str, Any]:
    """Copy an auto-annotated dataset into the training pipeline directory for instant fine-tuning."""
    with _JOBS_LOCK:
        job = _BATCH_JOBS.get(job_id)

    if job and job.get("status") == "completed" and job.get("dataset_dir"):
        src_dir = Path(job["dataset_dir"])
    else:
        candidate_dir = DATASETS_OUTPUT_DIR / job_id
        if candidate_dir.exists() and (candidate_dir / "data.yaml").exists():
            src_dir = candidate_dir
        else:
            raise ValueError(f"Job {job_id} is not completed or does not exist.")

    if not src_dir.exists():
        raise FileNotFoundError(f"Source dataset directory {src_dir} was not found.")

    target_name = target_name or f"auto_dataset_{job_id[:8]}"
    dest_dir = BASE_DIR / "data" / "datasets" / target_name
    dest_dir.mkdir(parents=True, exist_ok=True)

    # Copy files
    for item in ["images", "labels", "data.yaml"]:
        src_item = src_dir / item
        dest_item = dest_dir / item
        if src_item.is_dir():
            if dest_item.exists():
                shutil.rmtree(dest_item)
            shutil.copytree(src_item, dest_item)
        elif src_item.is_file():
            shutil.copy2(src_item, dest_item)

    dest_yaml = dest_dir / "data.yaml"
    return {
        "status": "success",
        "dataset_name": target_name,
        "dest_dir": str(dest_dir),
        "data_yaml": str(dest_yaml)
    }

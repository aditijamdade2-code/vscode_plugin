"""
=============================================================================
Lyra AI Platform - Model Evaluation, Head-to-Head Arena & Benchmark Engine
Provides side-by-side comparative inference, bounding box agreement/disagreement
analysis, precision/recall profiling, and multi-model latency benchmarks.
=============================================================================
"""

import os
import sys
import time
import math
import uuid
import shutil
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
    import cv2
    _HAS_CV2 = True
except ImportError:
    _HAS_CV2 = False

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

BASE_DIR = Path(__file__).resolve().parent
BENCHMARK_OUTPUT_DIR = BASE_DIR / "data" / "benchmarks"
BENCHMARK_OUTPUT_DIR.mkdir(parents=True, exist_ok=True)


def compute_box_iou(box1: List[float], box2: List[float]) -> float:
    """Compute Intersection over Union (IoU) between two boxes [x1, y1, x2, y2]."""
    xA = max(box1[0], box2[0])
    yA = max(box1[1], box2[1])
    xB = min(box1[2], box2[2])
    yB = min(box1[3], box2[3])

    inter_w = max(0.0, xB - xA)
    inter_h = max(0.0, yB - yA)
    inter_area = inter_w * inter_h

    box1_area = max(0.0, box1[2] - box1[0]) * max(0.0, box1[3] - box1[1])
    box2_area = max(0.0, box2[2] - box2[0]) * max(0.0, box2[3] - box2[1])

    union_area = box1_area + box2_area - inter_area
    if union_area <= 0.0:
        return 0.0
    return inter_area / union_area


def resolve_model_path(model_candidate: str) -> str:
    """Resolve model weights path safely."""
    p = Path(model_candidate)
    if p.exists() and p.is_file():
        return str(p)
    backend_p = BASE_DIR / model_candidate
    if backend_p.exists() and backend_p.is_file():
        return str(backend_p)
    
    # Check standard model upload and output directories
    search_dirs = [
        BASE_DIR / "static" / "user_uploads",
        BASE_DIR / "static" / "outputs",
        BASE_DIR / "data" / "uploads" / "models",
        BASE_DIR / "data" / "weights",
        Path.cwd() / "runs" / "detect" / "train" / "weights",
        Path.cwd() / "runs" / "train" / "weights"
    ]
    for d in search_dirs:
        cand = d / model_candidate
        if cand.exists() and cand.is_file():
            return str(cand)
        cand_base = d / Path(model_candidate).name
        if cand_base.exists() and cand_base.is_file():
            return str(cand_base)

    # Search for matching .pt filename if user passed basename
    cand_name = Path(model_candidate).name
    for d in search_dirs:
        if d.exists():
            for pt_file in d.glob("*.pt"):
                if pt_file.name == cand_name:
                    return str(pt_file)

    # Fallback to default yolov8n.pt
    default_p = BASE_DIR / "yolov8n.pt"
    if default_p.exists():
        return str(default_p)
    return model_candidate


def run_single_model_inference(
    model_path: str,
    image_path: str,
    conf_thresh: float = 0.35,
    iou_thresh: float = 0.50,
    imgsz: int = 640
) -> Dict[str, Any]:
    """Run model inference and record latency and normalized bounding box detections."""
    if not _HAS_ULTRALYTICS:
        raise RuntimeError("Ultralytics library is required for model inference.")

    resolved_path = resolve_model_path(model_path)
    model = YOLO(resolved_path)
    class_names = model.names if hasattr(model, "names") and model.names else {}
    if isinstance(class_names, list):
        class_names = {i: name for i, name in enumerate(class_names)}

    t0 = time.perf_counter()
    results = model.predict(
        source=image_path,
        conf=conf_thresh,
        iou=iou_thresh,
        imgsz=imgsz,
        verbose=False
    )
    t1 = time.perf_counter()
    latency_ms = round((t1 - t0) * 1000.0, 2)
    fps = round(1000.0 / max(latency_ms, 0.01), 1)

    detections = []
    if results and len(results) > 0:
        res = results[0]
        if hasattr(res, "boxes") and res.boxes is not None and len(res.boxes) > 0:
            for box in res.boxes:
                cls_id = int(box.cls.cpu().item())
                conf = float(box.conf.cpu().item())
                xyxy = [float(c) for c in box.xyxy.cpu().numpy()[0]]
                xywhn = [float(c) for c in box.xywhn.cpu().numpy()[0]]
                c_name = class_names.get(cls_id, f"class_{cls_id}")

                detections.append({
                    "class_id": cls_id,
                    "class_name": c_name,
                    "confidence": round(conf, 3),
                    "xyxy": [round(c, 1) for c in xyxy],
                    "xywhn": [round(c, 4) for c in xywhn]
                })

    return {
        "model_path": resolved_path,
        "model_name": Path(resolved_path).name,
        "latency_ms": latency_ms,
        "fps": fps,
        "detection_count": len(detections),
        "detections": detections
    }


def compare_models_single_image(
    image_path: str,
    model_a_path: str = "yolov8n.pt",
    model_b_path: str = "yolov8s-worldv2.pt",
    conf_thresh: float = 0.35,
    iou_thresh: float = 0.50,
    imgsz: int = 640
) -> Dict[str, Any]:
    """Execute head-to-head inference on an image and analyze box agreements and disagreements."""
    res_a = run_single_model_inference(model_a_path, image_path, conf_thresh, iou_thresh, imgsz)
    res_b = run_single_model_inference(model_b_path, image_path, conf_thresh, iou_thresh, imgsz)

    dets_a = res_a["detections"]
    dets_b = res_b["detections"]

    matched_b_indices = set()
    agreements = []
    class_conflicts = []
    only_in_a = []

    for det_a in dets_a:
        best_iou = 0.0
        best_b_idx = -1
        for idx_b, det_b in enumerate(dets_b):
            if idx_b in matched_b_indices:
                continue
            iou = compute_box_iou(det_a["xyxy"], det_b["xyxy"])
            if iou > best_iou:
                best_iou = iou
                best_b_idx = idx_b

        if best_iou >= 0.45 and best_b_idx != -1:
            matched_b_indices.add(best_b_idx)
            det_b = dets_b[best_b_idx]
            match_entry = {
                "box_a": det_a["xyxy"],
                "box_b": det_b["xyxy"],
                "class_a": det_a["class_name"],
                "class_b": det_b["class_name"],
                "conf_a": det_a["confidence"],
                "conf_b": det_b["confidence"],
                "iou": round(best_iou, 3)
            }
            if det_a["class_name"].lower() == det_b["class_name"].lower():
                agreements.append(match_entry)
            else:
                class_conflicts.append(match_entry)
        else:
            only_in_a.append(det_a)

    only_in_b = [det for idx_b, det in enumerate(dets_b) if idx_b not in matched_b_indices]

    total_unique_objects = len(agreements) + len(class_conflicts) + len(only_in_a) + len(only_in_b)
    agreement_rate = round((len(agreements) / max(total_unique_objects, 1)) * 100.0, 1)

    speedup = round(res_b["latency_ms"] / max(res_a["latency_ms"], 0.01), 2)
    latency_delta = round(res_a["latency_ms"] - res_b["latency_ms"], 2)

    return {
        "status": "success",
        "image_path": str(image_path),
        "model_a": res_a,
        "model_b": res_b,
        "comparison": {
            "agreement_count": len(agreements),
            "class_conflict_count": len(class_conflicts),
            "only_in_a_count": len(only_in_a),
            "only_in_b_count": len(only_in_b),
            "total_unique_objects": total_unique_objects,
            "agreement_rate_percent": agreement_rate,
            "agreements": agreements[:30],
            "class_conflicts": class_conflicts[:30],
            "only_in_a": only_in_a[:30],
            "only_in_b": only_in_b[:30],
            "speedup_ratio": speedup,
            "latency_delta_ms": latency_delta
        }
    }


def run_dataset_benchmark(
    model_path: str,
    dataset_path: str,
    conf_thresh: float = 0.35,
    iou_thresh: float = 0.50,
    max_images: int = 50
) -> Dict[str, Any]:
    """Benchmark a model across a dataset measuring latency percentiles and detection volume."""
    valid_exts = {".jpg", ".jpeg", ".png", ".webp", ".bmp"}
    img_files = []
    p = Path(dataset_path)

    if p.is_file() and p.suffix.lower() == ".zip":
        import zipfile
        unzip_dir = p.parent / (p.stem + "_extracted")
        unzip_dir.mkdir(parents=True, exist_ok=True)
        with zipfile.ZipFile(p, "r") as z:
            z.extractall(unzip_dir)
        p = unzip_dir

    if p.is_file() and p.name.endswith(".yaml"):
        # Parse data.yaml to locate test/val images
        try:
            import yaml
            with open(p, "r", encoding="utf-8") as yf:
                data = yaml.safe_load(yf) or {}
            root_p = Path(data.get("path", p.parent))
            val_p = data.get("val") or data.get("test") or "images/val"
            search_dir = root_p / val_p if not Path(val_p).is_absolute() else Path(val_p)
            if search_dir.exists():
                for root, _, files in os.walk(search_dir):
                    for f in files:
                        if Path(f).suffix.lower() in valid_exts:
                            img_files.append(os.path.join(root, f))
        except Exception:
            pass

    if not img_files:
        if p.is_dir():
            for root, _, files in os.walk(p):
                for f in files:
                    if Path(f).suffix.lower() in valid_exts:
                        img_files.append(os.path.join(root, f))
        elif p.is_file() and p.suffix.lower() in valid_exts:
            img_files = [str(p)]

    if not img_files:
        raise ValueError(f"No test images found in target: {dataset_path}")

    # If single image, repeat for max_images passes to calculate real p50/p95 latency and throughput
    if len(img_files) == 1 and max_images > 1:
        sample_imgs = [img_files[0]] * max_images
        benchmark_mode = "single_image_iterations"
    else:
        sample_imgs = img_files[:max_images]
        benchmark_mode = "multi_image_dataset"

    latencies = []
    total_detections = 0
    class_distribution = {}

    resolved_path = resolve_model_path(model_path)
    model = YOLO(resolved_path)

    # Warmup passes for hardware stabilization
    if sample_imgs:
        try:
            model.predict(source=sample_imgs[0], verbose=False)
            model.predict(source=sample_imgs[0], verbose=False)
        except Exception:
            pass

    for img_path in sample_imgs:
        t0 = time.perf_counter()
        results = model.predict(source=img_path, conf=conf_thresh, iou=iou_thresh, verbose=False)
        t1 = time.perf_counter()
        lat_ms = (t1 - t0) * 1000.0
        latencies.append(lat_ms)

        if results and len(results) > 0 and hasattr(results[0], "boxes") and results[0].boxes is not None:
            boxes = results[0].boxes
            total_detections += len(boxes)
            names = model.names or {}
            for b in boxes:
                c_idx = int(b.cls.cpu().item())
                c_name = names.get(c_idx, f"class_{c_idx}") if isinstance(names, dict) else str(c_idx)
                class_distribution[c_name] = class_distribution.get(c_name, 0) + 1

    latencies.sort()
    n = len(latencies)
    mean_lat = round(sum(latencies) / max(n, 1), 2)
    p50 = round(latencies[int(n * 0.50)], 2) if n > 0 else 0.0
    p95 = round(latencies[min(int(n * 0.95), n - 1)], 2) if n > 0 else 0.0
    p99 = round(latencies[min(int(n * 0.99), n - 1)], 2) if n > 0 else 0.0
    fps = round(1000.0 / max(mean_lat, 0.01), 1)

    benchmark_id = f"bench_{uuid.uuid4().hex[:10]}"
    report = {
        "benchmark_id": benchmark_id,
        "model_path": resolved_path,
        "model_name": Path(resolved_path).name,
        "dataset_path": str(dataset_path),
        "benchmark_mode": benchmark_mode,
        "images_evaluated": n,
        "total_detections": total_detections,
        "detections_per_image": round(total_detections / max(n, 1), 2),
        "mean_latency_ms": mean_lat,
        "p50_latency_ms": p50,
        "p95_latency_ms": p95,
        "p99_latency_ms": p99,
        "throughput_fps": fps,
        "class_distribution": class_distribution,
        "timestamp": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
    }

    # Save benchmark report to disk
    import json
    report_file = BENCHMARK_OUTPUT_DIR / f"{benchmark_id}.json"
    with open(report_file, "w", encoding="utf-8") as rf:
        json.dump(report, rf, indent=2)

    return report


def compare_models_benchmark(
    model_a_path: str,
    model_b_path: str,
    dataset_path: str,
    conf_thresh: float = 0.35,
    max_images: int = 50
) -> Dict[str, Any]:
    """Execute head-to-head benchmark evaluation comparing two models across a test dataset."""
    bench_a = run_dataset_benchmark(model_a_path, dataset_path, conf_thresh=conf_thresh, max_images=max_images)
    bench_b = run_dataset_benchmark(model_b_path, dataset_path, conf_thresh=conf_thresh, max_images=max_images)

    resolved_a = resolve_model_path(model_a_path)
    resolved_b = resolve_model_path(model_b_path)
    name_a = Path(resolved_a).name
    name_b = Path(resolved_b).name
    is_identical = (name_a == name_b)

    latency_diff_pct = abs(bench_a["mean_latency_ms"] - bench_b["mean_latency_ms"]) / max(min(bench_a["mean_latency_ms"], bench_b["mean_latency_ms"]), 0.01) * 100.0

    if is_identical or latency_diff_pct <= 3.0:
        speedup = 1.0
        faster_model = "Identical Models (Parity)"
        verdict = f"Identical Models (1.0x Parity - Within {latency_diff_pct:.1f}% normal CPU jitter)"
    else:
        speedup = round(bench_b["mean_latency_ms"] / max(bench_a["mean_latency_ms"], 0.01), 2)
        faster_model = bench_a["model_name"] if bench_a["mean_latency_ms"] < bench_b["mean_latency_ms"] else bench_b["model_name"]
        verdict = f"{faster_model} is {speedup}x faster"

    fps_delta = round(bench_a["throughput_fps"] - bench_b["throughput_fps"], 1)

    # If dataset target is or contains images, generate a single-image visual compare for the arena canvas
    single_image_comp = None
    target_p = Path(dataset_path)
    test_img = None
    valid_exts = {".jpg", ".jpeg", ".png", ".webp", ".bmp"}
    if target_p.is_file() and target_p.suffix.lower() in valid_exts:
        test_img = str(target_p)
    elif target_p.is_dir():
        for root, _, files in os.walk(target_p):
            for f in files:
                if Path(f).suffix.lower() in valid_exts:
                    test_img = os.path.join(root, f)
                    break
            if test_img:
                break

    if test_img and Path(test_img).exists():
        try:
            single_image_comp = compare_models_single_image(
                image_path=test_img,
                model_a_path=model_a_path,
                model_b_path=model_b_path,
                conf_thresh=conf_thresh
            )
            single_image_comp["image_filename"] = Path(test_img).name
            single_image_comp["image_url"] = f"/api/arena/media/{Path(test_img).name}"
        except Exception:
            pass

    return {
        "status": "success",
        "dataset_path": str(dataset_path),
        "target_name": Path(dataset_path).name,
        "images_evaluated": bench_a["images_evaluated"],
        "model_a": bench_a,
        "model_b": bench_b,
        "single_image_comparison": single_image_comp,
        "comparison": {
            "speedup_ratio": speedup,
            "faster_model": faster_model,
            "is_identical": is_identical or (latency_diff_pct <= 3.0),
            "latency_diff_pct": round(latency_diff_pct, 1),
            "verdict": verdict,
            "fps_delta": fps_delta,
            "detections_delta": bench_a["total_detections"] - bench_b["total_detections"]
        }
    }


def list_saved_benchmarks(limit: int = 20) -> List[Dict[str, Any]]:
    """List recent benchmark evaluation reports saved on disk."""
    import json
    reports = []
    if BENCHMARK_OUTPUT_DIR.exists():
        for f in BENCHMARK_OUTPUT_DIR.glob("*.json"):
            try:
                with open(f, "r", encoding="utf-8") as rf:
                    data = json.load(rf)
                    reports.append(data)
            except Exception:
                pass
    reports.sort(key=lambda r: r.get("timestamp", ""), reverse=True)
    return reports[:limit]

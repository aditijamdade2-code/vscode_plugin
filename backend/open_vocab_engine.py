"""
Zero-Shot Open-Vocabulary Detection & Text-Prompted Segmentation Studio Engine (Phase 16)
Lyra AI Platform - Visual Edge Inference & Active Learning Studio

Capabilities:
1. Open-Vocabulary Zero-Shot Detection: Powers arbitrary natural language object queries
   (e.g., "red sports car", "safety goggles", "laptop keyboard") using YOLO-World without retraining.
2. Instance Segmentation Mask Generation: Generates precise pixel polygons and alpha-blended
   masks for detected instances using YOLOv8-Seg.
3. Prompt-to-Dataset Auto-Labeler: Translates open-vocabulary detections across image pools
   into standard YOLO annotations (data.yaml, images, labels) with downloadable zip bundles.
"""

import os
import sys
import time
import shutil
import base64
import logging
from typing import Dict, List, Any, Optional, Tuple

import cv2
import numpy as np

# Ensure isolated YOLO config directory to prevent permission errors
_backend_dir = os.path.dirname(os.path.abspath(__file__))
yolo_cfg = os.path.join(_backend_dir, "yolo_config")
os.makedirs(yolo_cfg, exist_ok=True)
os.environ["YOLO_CONFIG_DIR"] = yolo_cfg

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
logger = logging.getLogger("open_vocab_engine")

OPEN_VOCAB_DATASETS_DIR = os.path.join(_backend_dir, "open_vocab_datasets")
os.makedirs(OPEN_VOCAB_DATASETS_DIR, exist_ok=True)

# In-memory model cache
_cached_world_model = None
_cached_seg_model = None


def get_world_model():
    """Loads and caches YOLO-World model for zero-shot text-prompted detection."""
    global _cached_world_model
    if _cached_world_model is None:
        from ultralytics import YOLOWorld
        model_path = os.path.join(_backend_dir, "yolov8s-worldv2.pt")
        if not os.path.exists(model_path):
            model_path = "yolov8s-worldv2.pt"
        logger.info(f"Loading YOLO-World model from {model_path}...")
        _cached_world_model = YOLOWorld(model_path)
    return _cached_world_model


def get_seg_model():
    """Loads and caches YOLOv8 segmentation model for mask generation."""
    global _cached_seg_model
    if _cached_seg_model is None:
        from ultralytics import YOLO
        model_path = os.path.join(_backend_dir, "yolov8n-seg.pt")
        if not os.path.exists(model_path):
            model_path = "yolov8n-seg.pt"
        logger.info(f"Loading YOLOv8-Seg model from {model_path}...")
        _cached_seg_model = YOLO(model_path)
    return _cached_seg_model


def _image_to_base64(img_bgr: np.ndarray, max_dim: int = 720) -> str:
    h, w = img_bgr.shape[:2]
    scale = max_dim / max(h, w, 1)
    if scale < 1.0:
        new_w, new_h = max(int(w * scale), 1), max(int(h * scale), 1)
        resized = cv2.resize(img_bgr, (new_w, new_h), interpolation=cv2.INTER_AREA)
    else:
        resized = img_bgr
    _, buffer = cv2.imencode(".jpg", resized, [int(cv2.IMWRITE_JPEG_QUALITY), 85])
    return "data:image/jpeg;base64," + base64.b64encode(buffer).decode("utf-8")


def _get_distinct_color(idx: int) -> Tuple[int, int, int]:
    """Generates bright, visually distinct BGR colors for classes."""
    colors = [
        (56, 189, 248),   # Sky Blue
        (52, 211, 153),   # Emerald
        (251, 146, 60),   # Orange
        (232, 121, 249),  # Fuchsia
        (250, 204, 21),   # Yellow
        (244, 63, 94),    # Rose
        (167, 139, 250),  # Purple
        (45, 212, 191)    # Teal
    ]
    return colors[idx % len(colors)]


# =============================================================================
# 1. OPEN-VOCABULARY ZERO-SHOT DETECTION
# =============================================================================

def predict_open_vocab(
    image_bgr_or_path: Any,
    prompts: List[str],
    conf_threshold: float = 0.20,
    iou_threshold: float = 0.50
) -> Dict[str, Any]:
    """
    Runs open-vocabulary detection using custom text prompts.
    prompts: list of strings, e.g. ["safety helmet", "reflective vest", "coffee mug"]
    """
    t_start = time.perf_counter()

    if isinstance(image_bgr_or_path, str):
        if not os.path.exists(image_bgr_or_path):
            # Fallback to demo image
            sample_img = os.path.join(_backend_dir, "sample_dataset", "images", "val", "sample_val_0.jpg")
            img_bgr = cv2.imread(sample_img) if os.path.exists(sample_img) else np.zeros((320, 320, 3), dtype=np.uint8)
        else:
            img_bgr = cv2.imread(image_bgr_or_path)
    elif isinstance(image_bgr_or_path, np.ndarray):
        img_bgr = image_bgr_or_path
    else:
        img_bgr = np.zeros((320, 320, 3), dtype=np.uint8)

    # Clean and sanitize prompts
    clean_prompts = [p.strip().lower() for p in prompts if p.strip()]
    if not clean_prompts:
        clean_prompts = ["person", "object", "car"]

    model = get_world_model()
    # Dynamically inject custom open-vocabulary vocabulary into YOLO-World
    model.set_classes(clean_prompts)

    results = model.predict(source=img_bgr, conf=conf_threshold, iou=iou_threshold, verbose=False, imgsz=320)
    t_ms = round((time.perf_counter() - t_start) * 1000.0, 1)

    detections = []
    overlay = img_bgr.copy()

    if results and len(results) > 0 and results[0].boxes is not None:
        boxes_obj = results[0].boxes
        for b in boxes_obj:
            score = float(b.conf[0].cpu().numpy())
            cls_id = int(b.cls[0].cpu().numpy())
            cname = clean_prompts[cls_id] if cls_id < len(clean_prompts) else f"class_{cls_id}"
            xyxy = [float(v) for v in b.xyxy[0].cpu().numpy().tolist()]

            detections.append({
                "class_id": cls_id,
                "class_name": cname,
                "confidence": round(score, 3),
                "box": [round(v, 1) for v in xyxy]
            })

            # Draw bounding box and label
            col = _get_distinct_color(cls_id)
            x1, y1, x2, y2 = [int(v) for v in xyxy]
            cv2.rectangle(overlay, (x1, y1), (x2, y2), col, 2)

            label = f"{cname} {score:.2f}"
            font_scale = 0.42
            (w_txt, h_txt), _ = cv2.getTextSize(label, cv2.FONT_HERSHEY_SIMPLEX, font_scale, 1)
            cv2.rectangle(overlay, (x1, max(0, y1 - h_txt - 8)), (x1 + w_txt + 8, y1), col, -1)
            cv2.putText(overlay, label, (x1 + 4, y1 - 4), cv2.FONT_HERSHEY_SIMPLEX, font_scale, (0, 0, 0), 1, cv2.LINE_AA)

    mean_conf = round(float(np.mean([d["confidence"] for d in detections])), 3) if detections else 0.0

    return {
        "status": "success",
        "mode": "open_vocab_detection",
        "latency_ms": t_ms,
        "prompts_queried": clean_prompts,
        "detections_count": len(detections),
        "mean_confidence": mean_conf,
        "detections": detections,
        "preview": _image_to_base64(overlay)
    }


# =============================================================================
# 2. INSTANCE SEGMENTATION MASK GENERATION
# =============================================================================

def predict_segmentation(
    image_bgr_or_path: Any,
    conf_threshold: float = 0.25,
    iou_threshold: float = 0.50
) -> Dict[str, Any]:
    """
    Runs instance segmentation using YOLOv8-Seg and renders transparent polygon overlays.
    """
    t_start = time.perf_counter()

    if isinstance(image_bgr_or_path, str):
        if not os.path.exists(image_bgr_or_path):
            sample_img = os.path.join(_backend_dir, "sample_dataset", "images", "val", "sample_val_0.jpg")
            img_bgr = cv2.imread(sample_img) if os.path.exists(sample_img) else np.zeros((320, 320, 3), dtype=np.uint8)
        else:
            img_bgr = cv2.imread(image_bgr_or_path)
    elif isinstance(image_bgr_or_path, np.ndarray):
        img_bgr = image_bgr_or_path
    else:
        img_bgr = np.zeros((320, 320, 3), dtype=np.uint8)

    model = get_seg_model()
    results = model.predict(source=img_bgr, conf=conf_threshold, iou=iou_threshold, verbose=False, imgsz=320)
    t_ms = round((time.perf_counter() - t_start) * 1000.0, 1)

    detections = []
    overlay = img_bgr.copy()
    mask_layer = np.zeros_like(img_bgr)

    if results and len(results) > 0 and results[0].boxes is not None:
        boxes_obj = results[0].boxes
        masks_obj = results[0].masks

        for idx, b in enumerate(boxes_obj):
            score = float(b.conf[0].cpu().numpy())
            cls_id = int(b.cls[0].cpu().numpy())
            cname = model.names.get(cls_id, f"class_{cls_id}")
            xyxy = [float(v) for v in b.xyxy[0].cpu().numpy().tolist()]

            polygon_points = []
            if masks_obj is not None and idx < len(masks_obj.xy):
                poly = masks_obj.xy[idx]
                if len(poly) > 0:
                    pts = np.int32([poly])
                    col = _get_distinct_color(cls_id)
                    cv2.fillPoly(mask_layer, pts, col)
                    cv2.polylines(overlay, pts, True, col, 2)
                    polygon_points = [[round(float(p[0]), 1), round(float(p[1]), 1)] for p in poly]

            detections.append({
                "class_id": cls_id,
                "class_name": cname,
                "confidence": round(score, 3),
                "box": [round(v, 1) for v in xyxy],
                "polygon_points_count": len(polygon_points),
                "polygon": polygon_points[:30] # first 30 points for preview
            })

            # Draw label
            col = _get_distinct_color(cls_id)
            x1, y1, x2, y2 = [int(v) for v in xyxy]
            cv2.rectangle(overlay, (x1, y1), (x2, y2), col, 1)
            lbl = f"{cname} {score:.2f} (Seg)"
            font_scale = 0.40
            (w_txt, h_txt), _ = cv2.getTextSize(lbl, cv2.FONT_HERSHEY_SIMPLEX, font_scale, 1)
            cv2.rectangle(overlay, (x1, max(0, y1 - h_txt - 6)), (x1 + w_txt + 6, y1), col, -1)
            cv2.putText(overlay, lbl, (x1 + 3, y1 - 3), cv2.FONT_HERSHEY_SIMPLEX, font_scale, (0, 0, 0), 1, cv2.LINE_AA)

    # Alpha blend masks with base image
    cv2.addWeighted(mask_layer, 0.40, overlay, 0.60, 0, overlay)

    return {
        "status": "success",
        "mode": "instance_segmentation",
        "latency_ms": t_ms,
        "segments_count": len(detections),
        "detections": detections,
        "preview": _image_to_base64(overlay)
    }


# =============================================================================
# 3. PROMPT-TO-DATASET AUTO-LABELER
# =============================================================================

def autolabel_dataset(
    prompts: List[str],
    image_dir: Optional[str] = None,
    conf_threshold: float = 0.25,
    dataset_name: Optional[str] = None,
    max_images: int = 50
) -> Dict[str, Any]:
    """
    Auto-labels unlabelled frames using YOLO-World with the given text prompts,
    generating a complete YOLO dataset with images, labels (.txt), data.yaml, and zip.
    """
    clean_prompts = [p.strip().lower() for p in prompts if p.strip()]
    if not clean_prompts:
        return {"status": "error", "message": "No text prompts specified for auto-labeling."}

    if not image_dir or not os.path.isdir(image_dir):
        sample_val = os.path.join(_backend_dir, "sample_dataset", "images", "val")
        if os.path.isdir(sample_val):
            image_dir = sample_val
        else:
            return {"status": "error", "message": "Source image directory not found."}

    valid_exts = {".jpg", ".jpeg", ".png", ".bmp", ".webp"}
    image_files = []
    for root, _, files in os.walk(image_dir):
        for f in files:
            if os.path.splitext(f)[1].lower() in valid_exts:
                image_files.append(os.path.join(root, f))
                if len(image_files) >= max_images:
                    break
        if len(image_files) >= max_images:
            break

    if not image_files:
        return {"status": "error", "message": "No valid images found in source directory."}

    name = dataset_name or f"openvocab_dataset_{int(time.time())}"
    target_dir = os.path.join(OPEN_VOCAB_DATASETS_DIR, name)
    img_target = os.path.join(target_dir, "images")
    lbl_target = os.path.join(target_dir, "labels")
    os.makedirs(img_target, exist_ok=True)
    os.makedirs(lbl_target, exist_ok=True)

    model = get_world_model()
    model.set_classes(clean_prompts)

    total_boxes = 0

    for fpath in image_files:
        fname = os.path.basename(fpath)
        shutil.copy2(fpath, os.path.join(img_target, fname))

        img = cv2.imread(fpath)
        if img is None:
            continue
        h_img, w_img = img.shape[:2]

        results = model.predict(source=img, conf=conf_threshold, verbose=False, imgsz=320)
        label_lines = []

        if results and len(results) > 0 and results[0].boxes is not None:
            for b in results[0].boxes:
                cls_id = int(b.cls[0].cpu().numpy())
                xyxy = b.xyxy[0].cpu().numpy().tolist()
                x1, y1, x2, y2 = xyxy

                # Convert to normalized YOLO coordinates
                xc = ((x1 + x2) / 2.0) / w_img
                yc = ((y1 + y2) / 2.0) / h_img
                w = (x2 - x1) / w_img
                h = (y2 - y1) / h_img

                label_lines.append(f"{cls_id} {xc:.6f} {yc:.6f} {w:.6f} {h:.6f}")
                total_boxes += 1

        base_name = os.path.splitext(fname)[0]
        with open(os.path.join(lbl_target, f"{base_name}.txt"), "w", encoding="utf-8") as lf:
            lf.write("\n".join(label_lines))

    # Write data.yaml
    yaml_lines = [
        f"path: {os.path.abspath(target_dir)}",
        "train: images",
        "val: images",
        "",
        "names:"
    ]
    for idx, cname in enumerate(clean_prompts):
        yaml_lines.append(f"  {idx}: {cname}")

    with open(os.path.join(target_dir, "data.yaml"), "w", encoding="utf-8") as yf:
        yf.write("\n".join(yaml_lines) + "\n")

    # Create zip archive
    zip_base = os.path.join(OPEN_VOCAB_DATASETS_DIR, name)
    shutil.make_archive(zip_base, "zip", target_dir)
    zip_path = f"{zip_base}.zip"
    zip_size_mb = round(os.path.getsize(zip_path) / (1024 * 1024), 2)

    return {
        "status": "success",
        "dataset_name": name,
        "classes": clean_prompts,
        "images_annotated": len(image_files),
        "total_bounding_boxes": total_boxes,
        "zip_filename": f"{name}.zip",
        "zip_size_mb": zip_size_mb,
        "dataset_path": target_dir
    }

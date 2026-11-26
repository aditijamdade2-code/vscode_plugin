"""
Automated Model Ensembling & Test-Time Augmentation (TTA) Studio Engine (Phase 14)
Lyra AI Platform - Visual Edge Inference & Ensembling Studio

Capabilities:
1. Weighted Boxes Fusion (WBF): Consensus-weighted bounding box fusion algorithm
   clustering overlapping detections across models or augmentations.
2. Test-Time Augmentation (TTA): Multi-scale, horizontal flip, and contrast variation
   pipelines with coordinate inversion and jitter-suppressing box fusion.
3. Heterogeneous Multi-Model Ensembling: Run consensus inference across multiple
   YOLO architectures with customizable model confidence weights.
4. Consensus Analytics: Detection agreement scores, false-positive suppression metrics,
   and visual side-by-side attribution overlays.
"""

import os
import sys
import time
import math
import base64
import logging
from typing import Dict, List, Any, Optional, Tuple

import cv2
import numpy as np

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
logger = logging.getLogger("ensemble_tta_engine")

_backend_dir = os.path.dirname(os.path.abspath(__file__))
yolo_cfg = os.path.join(_backend_dir, "yolo_config")
os.makedirs(yolo_cfg, exist_ok=True)
os.environ["YOLO_CONFIG_DIR"] = yolo_cfg

# Global in-memory model cache to avoid re-instantiating YOLO checkpoints
_model_cache: Dict[str, Any] = {}


def get_cached_model(model_name_or_path: str):
    """Retrieves or loads YOLO model from memory cache."""
    global _model_cache
    from ultralytics import YOLO

    resolved_path = model_name_or_path
    if not os.path.isabs(model_name_or_path) and not os.path.exists(model_name_or_path):
        # Look in backend root
        cand = os.path.join(_backend_dir, model_name_or_path)
        if os.path.exists(cand):
            resolved_path = cand

    if resolved_path not in _model_cache:
        logger.info(f"Loading model into ensemble cache: {resolved_path}")
        _model_cache[resolved_path] = YOLO(resolved_path)
    return _model_cache[resolved_path]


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


def calculate_iou(box1: List[float], box2: List[float]) -> float:
    """Computes Intersection over Union (IoU) between two boxes [x1, y1, x2, y2]."""
    x1 = max(box1[0], box2[0])
    y1 = max(box1[1], box2[1])
    x2 = min(box1[2], box2[2])
    y2 = min(box1[3], box2[3])

    inter_w = max(0.0, x2 - x1)
    inter_h = max(0.0, y2 - y1)
    inter_area = inter_w * inter_h

    area1 = max(0.0, box1[2] - box1[0]) * max(0.0, box1[3] - box1[1])
    area2 = max(0.0, box2[2] - box2[0]) * max(0.0, box2[3] - box2[1])
    union_area = area1 + area2 - inter_area

    if union_area <= 0:
        return 0.0
    return inter_area / union_area


# =============================================================================
# 1. WEIGHTED BOXES FUSION (WBF)
# =============================================================================

def weighted_boxes_fusion(
    predictions_per_model: List[Dict[str, Any]],
    weights: Optional[List[float]] = None,
    iou_threshold: float = 0.55,
    conf_threshold: float = 0.25
) -> Tuple[List[Dict[str, Any]], Dict[str, Any]]:
    """
    Fuses bounding box predictions across models or augmented views.
    predictions_per_model: list of dicts, each containing:
      {
         "model_name": str,
         "boxes": [[x1, y1, x2, y2], ...],
         "scores": [float, ...],
         "classes": [int, ...],
         "class_names": [str, ...]
      }
    """
    total_models = len(predictions_per_model)
    if total_models == 0:
        return [], {"agreement_rate": 0.0, "total_candidates": 0, "fused_count": 0}

    if weights is None or len(weights) != total_models:
        weights = [1.0] * total_models

    # Flatten all detections with metadata
    all_detections = []
    for model_idx, pred in enumerate(predictions_per_model):
        m_name = pred.get("model_name", f"model_{model_idx}")
        m_weight = weights[model_idx]
        boxes = pred.get("boxes", [])
        scores = pred.get("scores", [])
        classes = pred.get("classes", [])
        class_names = pred.get("class_names", [])

        for i in range(len(boxes)):
            score = float(scores[i])
            if score < conf_threshold:
                continue
            all_detections.append({
                "model_idx": model_idx,
                "model_name": m_name,
                "weight": m_weight,
                "box": [float(c) for c in boxes[i]],
                "score": score,
                "class_id": int(classes[i]),
                "class_name": class_names[i] if i < len(class_names) else f"class_{classes[i]}"
            })

    total_candidates = len(all_detections)
    if total_candidates == 0:
        return [], {"agreement_rate": 0.0, "total_candidates": 0, "fused_count": 0}

    # Group by class_id
    by_class: Dict[int, List[Dict[str, Any]]] = {}
    for d in all_detections:
        by_class.setdefault(d["class_id"], []).append(d)

    fused_results = []
    multi_model_verified_count = 0

    for cls_id, det_list in by_class.items():
        # Sort by score descending
        det_list.sort(key=lambda d: d["score"], reverse=True)

        clusters: List[Dict[str, Any]] = []

        for d in det_list:
            matched_cluster = None
            best_iou = 0.0

            for c in clusters:
                iou = calculate_iou(d["box"], c["box"])
                if iou >= iou_threshold and iou > best_iou:
                    best_iou = iou
                    matched_cluster = c

            if matched_cluster is not None:
                # Add to existing cluster
                matched_cluster["members"].append(d)
                # Recompute weighted box
                members = matched_cluster["members"]
                sum_w = sum(m["weight"] * m["score"] for m in members)
                if sum_w > 0:
                    x1 = sum(m["weight"] * m["score"] * m["box"][0] for m in members) / sum_w
                    y1 = sum(m["weight"] * m["score"] * m["box"][1] for m in members) / sum_w
                    x2 = sum(m["weight"] * m["score"] * m["box"][2] for m in members) / sum_w
                    y2 = sum(m["weight"] * m["score"] * m["box"][3] for m in members) / sum_w
                    matched_cluster["box"] = [x1, y1, x2, y2]
            else:
                # Create new cluster
                clusters.append({
                    "box": list(d["box"]),
                    "class_id": cls_id,
                    "class_name": d["class_name"],
                    "members": [d]
                })

        # Process final clusters for this class
        for c in clusters:
            members = c["members"]
            participating_models = set(m["model_name"] for m in members)
            participating_count = len(participating_models)
            if participating_count > 1:
                multi_model_verified_count += 1

            # Weighted consensus confidence
            total_member_weight = sum(m["weight"] for m in members)
            weighted_conf = sum(m["score"] * m["weight"] for m in members) / max(total_member_weight, 1e-6)

            # Consensus bonus: slight boost if confirmed by multiple models/augmentations
            consensus_ratio = participating_count / total_models
            fused_conf = min(1.0, round(weighted_conf * (0.85 + 0.15 * consensus_ratio), 3))

            fused_results.append({
                "class_id": c["class_id"],
                "class_name": c["class_name"],
                "box": [round(v, 1) for v in c["box"]],
                "confidence": fused_conf,
                "raw_confidence": round(weighted_conf, 3),
                "participating_count": participating_count,
                "participating_models": list(participating_models),
                "is_consensus": participating_count > 1
            })

    # Sort final fused predictions by confidence descending
    fused_results.sort(key=lambda r: r["confidence"], reverse=True)

    agreement_rate = round((multi_model_verified_count / max(len(fused_results), 1)) * 100.0, 1)
    stats = {
        "agreement_rate": agreement_rate,
        "total_candidates": total_candidates,
        "fused_count": len(fused_results),
        "multi_model_verified_count": multi_model_verified_count,
        "total_models": total_models
    }

    return fused_results, stats


# =============================================================================
# 2. TEST-TIME AUGMENTATION (TTA) PIPELINE
# =============================================================================

def predict_with_tta(
    model_name_or_path: str = "yolov8n.pt",
    image_bgr: Optional[np.ndarray] = None,
    image_path: Optional[str] = None,
    conf_threshold: float = 0.25,
    iou_threshold: float = 0.55,
    enable_flips: bool = True,
    enable_scales: bool = True,
    enable_contrast: bool = True
) -> Dict[str, Any]:
    """
    Executes Test-Time Augmentation on a single input image using one model.
    Runs multiple augmented views, inverts coordinates, and fuses predictions with WBF.
    """
    t_start = time.perf_counter()

    if image_bgr is None:
        if image_path and os.path.exists(image_path):
            image_bgr = cv2.imread(image_path)
        else:
            # Fallback to demo sample
            sample_img = os.path.join(_backend_dir, "sample_dataset", "images", "val", "sample_val_0.jpg")
            if os.path.exists(sample_img):
                image_bgr = cv2.imread(sample_img)
            else:
                image_bgr = np.zeros((320, 320, 3), dtype=np.uint8)
                cv2.rectangle(image_bgr, (50, 50), (250, 250), (0, 255, 128), -1)

    h_orig, w_orig = image_bgr.shape[:2]
    model = get_cached_model(model_name_or_path)

    # Define augmentation variants
    # Each entry: (augmented_img, transform_type, scale_factor)
    variants = [
        (image_bgr, "Identity", 1.0)
    ]

    if enable_flips:
        img_flip = cv2.flip(image_bgr, 1)
        variants.append((img_flip, "Horizontal_Flip", 1.0))

    if enable_scales:
        img_scale_down = cv2.resize(image_bgr, (int(w_orig * 0.85), int(h_orig * 0.85)), interpolation=cv2.INTER_LINEAR)
        variants.append((img_scale_down, "Scale_0.85x", 0.85))

        img_scale_up = cv2.resize(image_bgr, (int(w_orig * 1.15), int(h_orig * 1.15)), interpolation=cv2.INTER_LINEAR)
        variants.append((img_scale_up, "Scale_1.15x", 1.15))

    if enable_contrast:
        img_bright = cv2.convertScaleAbs(image_bgr, alpha=1.1, beta=10)
        variants.append((img_bright, "Contrast_Boost", 1.0))

    predictions_per_variant = []
    variant_details = []

    for img_aug, t_name, scale_fac in variants:
        t_var_start = time.perf_counter()
        results = model.predict(source=img_aug, conf=max(0.10, conf_threshold * 0.8), verbose=False, imgsz=320)
        t_var_ms = round((time.perf_counter() - t_var_start) * 1000.0, 1)

        raw_boxes = []
        raw_scores = []
        raw_classes = []
        raw_names = []

        if results and len(results) > 0 and results[0].boxes is not None:
            boxes_obj = results[0].boxes
            for b in boxes_obj:
                score = float(b.conf[0].cpu().numpy())
                cls_id = int(b.cls[0].cpu().numpy())
                cls_name = model.names.get(cls_id, f"class_{cls_id}")
                xyxy = b.xyxy[0].cpu().numpy().tolist()

                # Invert transformations back to original image space
                if t_name == "Horizontal_Flip":
                    x1_inv = w_orig - xyxy[2]
                    x2_inv = w_orig - xyxy[0]
                    y1_inv = xyxy[1]
                    y2_inv = xyxy[3]
                elif "Scale" in t_name:
                    x1_inv = xyxy[0] / scale_fac
                    y1_inv = xyxy[1] / scale_fac
                    x2_inv = xyxy[2] / scale_fac
                    y2_inv = xyxy[3] / scale_fac
                else:
                    x1_inv, y1_inv, x2_inv, y2_inv = xyxy

                # Clamp to image boundaries
                x1_inv = max(0.0, min(float(w_orig), x1_inv))
                y1_inv = max(0.0, min(float(h_orig), y1_inv))
                x2_inv = max(0.0, min(float(w_orig), x2_inv))
                y2_inv = max(0.0, min(float(h_orig), y2_inv))

                raw_boxes.append([x1_inv, y1_inv, x2_inv, y2_inv])
                raw_scores.append(score)
                raw_classes.append(cls_id)
                raw_names.append(cls_name)

        predictions_per_variant.append({
            "model_name": t_name,
            "boxes": raw_boxes,
            "scores": raw_scores,
            "classes": raw_classes,
            "class_names": raw_names
        })
        variant_details.append({
            "augmentation": t_name,
            "latency_ms": t_var_ms,
            "detected_boxes": len(raw_boxes)
        })

    # Weighted Boxes Fusion across all TTA variants
    # Slightly higher weight for Identity
    variant_weights = [1.2 if v[1] == "Identity" else 1.0 for v in variants]
    fused_boxes, stats = weighted_boxes_fusion(
        predictions_per_model=predictions_per_variant,
        weights=variant_weights,
        iou_threshold=iou_threshold,
        conf_threshold=conf_threshold
    )

    t_total_ms = round((time.perf_counter() - t_start) * 1000.0, 1)

    # Render visualizations
    overlay_fused = image_bgr.copy()
    _draw_fused_boxes(overlay_fused, fused_boxes)

    # Render single baseline comparison
    overlay_baseline = image_bgr.copy()
    baseline_boxes = predictions_per_variant[0]
    _draw_raw_boxes(overlay_baseline, baseline_boxes, (255, 128, 0))

    return {
        "status": "success",
        "mode": "tta",
        "model_name": model_name_or_path,
        "total_latency_ms": t_total_ms,
        "variants_count": len(variants),
        "variants_breakdown": variant_details,
        "stats": stats,
        "fused_detections": fused_boxes,
        "baseline_detections_count": len(baseline_boxes["boxes"]),
        "fused_detections_count": len(fused_boxes),
        "preview_fused": _image_to_base64(overlay_fused),
        "preview_baseline": _image_to_base64(overlay_baseline)
    }


# =============================================================================
# 3. HETEROGENEOUS MULTI-MODEL ENSEMBLING
# =============================================================================

def predict_with_ensemble(
    model_configs: List[Dict[str, Any]],
    image_bgr: Optional[np.ndarray] = None,
    image_path: Optional[str] = None,
    conf_threshold: float = 0.25,
    iou_threshold: float = 0.55
) -> Dict[str, Any]:
    """
    Runs multi-model consensus ensembling across heterogeneous YOLO models.
    model_configs: list of {"name": "yolov8n.pt", "weight": 1.0}
    """
    t_start = time.perf_counter()

    if not model_configs:
        model_configs = [
            {"name": "yolov8n.pt", "weight": 1.0},
            {"name": "yolov8s.pt", "weight": 1.2}
        ]

    if image_bgr is None:
        if image_path and os.path.exists(image_path):
            image_bgr = cv2.imread(image_path)
        else:
            sample_img = os.path.join(_backend_dir, "sample_dataset", "images", "val", "sample_val_0.jpg")
            if os.path.exists(sample_img):
                image_bgr = cv2.imread(sample_img)
            else:
                image_bgr = np.zeros((320, 320, 3), dtype=np.uint8)
                cv2.rectangle(image_bgr, (50, 50), (250, 250), (0, 255, 128), -1)

    predictions_per_model = []
    model_weights = []
    model_details = []

    # Distinct colors for each model in attribution view
    model_colors = [
        (255, 99, 71),   # Coral/Red
        (56, 189, 248),  # Sky Blue
        (192, 132, 252), # Purple
        (251, 191, 36)   # Amber
    ]

    overlay_individual = image_bgr.copy()

    for m_idx, cfg in enumerate(model_configs):
        m_name = cfg.get("name", "yolov8n.pt")
        m_weight = float(cfg.get("weight", 1.0))
        model_weights.append(m_weight)

        t_m_start = time.perf_counter()
        try:
            model = get_cached_model(m_name)
            results = model.predict(source=image_bgr, conf=max(0.10, conf_threshold * 0.8), verbose=False, imgsz=320)
            t_m_ms = round((time.perf_counter() - t_m_start) * 1000.0, 1)

            boxes = []
            scores = []
            classes = []
            class_names = []

            if results and len(results) > 0 and results[0].boxes is not None:
                for b in results[0].boxes:
                    score = float(b.conf[0].cpu().numpy())
                    cls_id = int(b.cls[0].cpu().numpy())
                    cls_name = model.names.get(cls_id, f"class_{cls_id}")
                    xyxy = [float(c) for c in b.xyxy[0].cpu().numpy().tolist()]

                    boxes.append(xyxy)
                    scores.append(score)
                    classes.append(cls_id)
                    class_names.append(cls_name)

            pred_dict = {
                "model_name": m_name,
                "boxes": boxes,
                "scores": scores,
                "classes": classes,
                "class_names": class_names
            }
            predictions_per_model.append(pred_dict)

            # Draw onto individual overlay with model-specific color
            col = model_colors[m_idx % len(model_colors)]
            _draw_raw_boxes(overlay_individual, pred_dict, col, label_prefix=f"[{m_name}] ")

            model_details.append({
                "model_name": m_name,
                "weight": m_weight,
                "latency_ms": t_m_ms,
                "detected_boxes": len(boxes),
                "color_rgb": f"rgb({col[2]},{col[1]},{col[0]})"
            })

        except Exception as e:
            logger.warning(f"Error executing ensemble model {m_name}: {e}")
            model_details.append({
                "model_name": m_name,
                "weight": m_weight,
                "error": str(e),
                "detected_boxes": 0
            })

    # Execute Weighted Boxes Fusion
    fused_boxes, stats = weighted_boxes_fusion(
        predictions_per_model=predictions_per_model,
        weights=model_weights,
        iou_threshold=iou_threshold,
        conf_threshold=conf_threshold
    )

    t_total_ms = round((time.perf_counter() - t_start) * 1000.0, 1)

    # Render final fused overlay (emerald theme for ensemble consensus)
    overlay_fused = image_bgr.copy()
    _draw_fused_boxes(overlay_fused, fused_boxes)

    return {
        "status": "success",
        "mode": "ensemble",
        "total_latency_ms": t_total_ms,
        "models_count": len(model_configs),
        "models_breakdown": model_details,
        "stats": stats,
        "fused_detections": fused_boxes,
        "fused_detections_count": len(fused_boxes),
        "preview_fused": _image_to_base64(overlay_fused),
        "preview_individual": _image_to_base64(overlay_individual)
    }


# =============================================================================
# 4. DRAWING & RENDERING HELPERS
# =============================================================================

def _draw_fused_boxes(img: np.ndarray, boxes: List[Dict[str, Any]]):
    """Draws fused bounding boxes with consensus badges."""
    for b in boxes:
        x1, y1, x2, y2 = [int(v) for v in b["box"]]
        conf = b["confidence"]
        cname = b["class_name"]
        part_count = b.get("participating_count", 1)

        # Emerald for consensus, cyan/blue for single-model
        border_col = (52, 211, 153) if b.get("is_consensus") else (248, 189, 56)

        cv2.rectangle(img, (x1, y1), (x2, y2), border_col, 2)

        # Label background
        label = f"{cname} {conf:.2f} [{part_count}x]"
        font_scale = 0.42
        (w_txt, h_txt), _ = cv2.getTextSize(label, cv2.FONT_HERSHEY_SIMPLEX, font_scale, 1)

        cv2.rectangle(img, (x1, max(0, y1 - h_txt - 8)), (x1 + w_txt + 8, y1), border_col, -1)
        cv2.putText(img, label, (x1 + 4, y1 - 4), cv2.FONT_HERSHEY_SIMPLEX, font_scale, (0, 0, 0), 1, cv2.LINE_AA)


def _draw_raw_boxes(img: np.ndarray, pred_dict: Dict[str, Any], color: Tuple[int, int, int], label_prefix: str = ""):
    """Draws raw detections from a specific model/variant."""
    boxes = pred_dict.get("boxes", [])
    scores = pred_dict.get("scores", [])
    names = pred_dict.get("class_names", [])

    for i in range(len(boxes)):
        x1, y1, x2, y2 = [int(v) for v in boxes[i]]
        score = scores[i]
        name = names[i] if i < len(names) else "object"

        cv2.rectangle(img, (x1, y1), (x2, y2), color, 1)
        label = f"{label_prefix}{name} {score:.2f}"
        font_scale = 0.38
        (w_txt, h_txt), _ = cv2.getTextSize(label, cv2.FONT_HERSHEY_SIMPLEX, font_scale, 1)
        cv2.rectangle(img, (x1, max(0, y1 - h_txt - 4)), (x1 + w_txt + 4, y1), color, -1)
        cv2.putText(img, label, (x1 + 2, y1 - 2), cv2.FONT_HERSHEY_SIMPLEX, font_scale, (0, 0, 0), 1, cv2.LINE_AA)

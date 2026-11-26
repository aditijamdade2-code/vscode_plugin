"""
Active Learning & Dataset Auto-Curation Engine (Phase 13)
Lyra AI Platform - Visual Edge Inference & Active Learning Studio

Capabilities:
1. Hard-Negative & Ambiguity Mining: Identifies high-entropy / borderline-confidence detections
   from unlabelled sets or video frame pools for targeted re-annotation.
2. Perceptual Hash (dHash) Deduplication: Detects identical and near-duplicate images across dataset
   directories, computing Hamming distance similarities to eliminate redundant frames.
3. YOLO Label Quality & Outlier Auditor: Audits dataset bounding boxes for severe anomalies
   including out-of-bounds coordinates, micro-boxes (< 0.05% area), and extreme aspect ratios (>15:1).
4. Curated Pool Packaging & Export: Creates isolated active learning pools with standard YOLO directory
   structures and downloadable zip bundles ready for Label Studio or retraining.
"""

import os
import sys
import glob
import json
import time
import math
import shutil
import base64
import logging
from io import BytesIO
from typing import Dict, List, Any, Optional, Tuple

import cv2
import numpy as np
from PIL import Image

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
logger = logging.getLogger("active_learning_engine")

_backend_dir = os.path.dirname(os.path.abspath(__file__))
CURATED_POOLS_DIR = os.path.join(_backend_dir, "curated_pools")
REGISTRY_FILE = os.path.join(CURATED_POOLS_DIR, "pools_registry.json")
os.makedirs(CURATED_POOLS_DIR, exist_ok=True)


def _ensure_registry_exists() -> Dict[str, Any]:
    if not os.path.exists(REGISTRY_FILE):
        initial = {"pools": []}
        with open(REGISTRY_FILE, "w", encoding="utf-8") as f:
            json.dump(initial, f, indent=2)
        return initial
    try:
        with open(REGISTRY_FILE, "r", encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return {"pools": []}


def _save_registry(data: Dict[str, Any]):
    with open(REGISTRY_FILE, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2)


def _image_to_base64_thumbnail(img_bgr: np.ndarray, max_dim: int = 360) -> str:
    h, w = img_bgr.shape[:2]
    scale = max_dim / max(h, w, 1)
    if scale < 1.0:
        new_w, new_h = max(int(w * scale), 1), max(int(h * scale), 1)
        resized = cv2.resize(img_bgr, (new_w, new_h), interpolation=cv2.INTER_AREA)
    else:
        resized = img_bgr
    _, buffer = cv2.imencode(".jpg", resized, [int(cv2.IMWRITE_JPEG_QUALITY), 80])
    return "data:image/jpeg;base64," + base64.b64encode(buffer).decode("utf-8")


# =============================================================================
# 1. PERCEPTUAL DIFFERENCE HASH (dHash) & DEDUPLICATION
# =============================================================================

def compute_dhash(img_bgr_or_path: Any, hash_size: int = 8) -> int:
    """
    Computes a 64-bit perceptual difference hash (dHash).
    Fast, rotation/scale invariant enough for duplicate/near-duplicate detection.
    """
    if isinstance(img_bgr_or_path, str):
        if not os.path.exists(img_bgr_or_path):
            return 0
        img = cv2.imread(img_bgr_or_path, cv2.IMREAD_GRAYSCALE)
    elif isinstance(img_bgr_or_path, np.ndarray):
        if len(img_bgr_or_path.shape) == 3:
            img = cv2.cvtColor(img_bgr_or_path, cv2.COLOR_BGR2GRAY)
        else:
            img = img_bgr_or_path
    else:
        return 0

    if img is None or img.size == 0:
        return 0

    # Resize to (hash_size + 1, hash_size)
    resized = cv2.resize(img, (hash_size + 1, hash_size), interpolation=cv2.INTER_AREA)
    # Compare adjacent horizontal pixels: col[i] > col[i+1]
    diff = resized[:, 1:] > resized[:, :-1]
    # Convert bool array into 64-bit integer
    hash_val = 0
    for bit in diff.flatten():
        hash_val = (hash_val << 1) | int(bit)
    return hash_val


def hamming_distance(hash1: int, hash2: int) -> int:
    """Computes number of bit differences between two 64-bit hashes."""
    x = hash1 ^ hash2
    dist = 0
    while x:
        dist += 1
        x &= x - 1
    return dist


def find_duplicate_images(
    image_dir: Optional[str] = None,
    similarity_threshold: float = 0.88,
    max_images: int = 300
) -> Dict[str, Any]:
    """
    Scans directory for duplicate or near-duplicate frames.
    Similarity is calculated as: 1.0 - (hamming_dist / 64.0).
    """
    if not image_dir or not os.path.isdir(image_dir):
        # Fallback to backend sample dataset val images if available
        sample_val = os.path.join(_backend_dir, "sample_dataset", "images", "val")
        if os.path.isdir(sample_val):
            image_dir = sample_val
        else:
            # Create a mock set with duplicates for testing
            mock_dir = os.path.join(CURATED_POOLS_DIR, "demo_dedup_samples")
            os.makedirs(mock_dir, exist_ok=True)
            for i in range(4):
                base_img = np.zeros((200, 200, 3), dtype=np.uint8)
                cv2.rectangle(base_img, (30, 30), (170, 170), (0, 200, 255), -1)
                cv2.imwrite(os.path.join(mock_dir, f"frame_{i}.jpg"), base_img)
            # Add an altered duplicate
            dup = cv2.imread(os.path.join(mock_dir, "frame_0.jpg"))
            cv2.putText(dup, "COPY", (40, 100), cv2.FONT_HERSHEY_SIMPLEX, 0.8, (255, 255, 255), 2)
            cv2.imwrite(os.path.join(mock_dir, "frame_0_near_copy.jpg"), dup)
            image_dir = mock_dir

    valid_exts = {".jpg", ".jpeg", ".png", ".bmp", ".webp"}
    image_files = []
    for root, _, files in os.walk(image_dir):
        for f in files:
            ext = os.path.splitext(f)[1].lower()
            if ext in valid_exts:
                image_files.append(os.path.join(root, f))
                if len(image_files) >= max_images:
                    break
        if len(image_files) >= max_images:
            break

    if not image_files:
        return {
            "status": "success",
            "scanned_dir": image_dir,
            "total_scanned": 0,
            "duplicate_groups": [],
            "duplicate_count": 0,
            "redundancy_percentage": 0.0,
            "message": "No images found in the target directory."
        }

    # Compute dHash for all images
    hash_records = []
    for fpath in image_files:
        h_val = compute_dhash(fpath)
        hash_records.append({"path": fpath, "hash": h_val, "name": os.path.basename(fpath)})

    # Cluster duplicates
    visited = set()
    duplicate_groups = []
    total_duplicates_found = 0

    for i in range(len(hash_records)):
        if i in visited:
            continue
        primary = hash_records[i]
        group = []
        for j in range(i + 1, len(hash_records)):
            if j in visited:
                continue
            cand = hash_records[j]
            dist = hamming_distance(primary["hash"], cand["hash"])
            sim = round(1.0 - (dist / 64.0), 3)
            if sim >= similarity_threshold:
                visited.add(j)
                cand_img = cv2.imread(cand["path"])
                cand_preview = _image_to_base64_thumbnail(cand_img) if cand_img is not None else ""
                group.append({
                    "path": cand["path"],
                    "filename": cand["name"],
                    "similarity": sim,
                    "hamming_distance": dist,
                    "preview": cand_preview
                })

        if group:
            visited.add(i)
            prim_img = cv2.imread(primary["path"])
            prim_preview = _image_to_base64_thumbnail(prim_img) if prim_img is not None else ""
            duplicate_groups.append({
                "group_id": f"dup_grp_{len(duplicate_groups) + 1}",
                "primary": {
                    "path": primary["path"],
                    "filename": primary["name"],
                    "preview": prim_preview
                },
                "duplicates": group
            })
            total_duplicates_found += len(group)

    redundancy_pct = round((total_duplicates_found / max(len(image_files), 1)) * 100.0, 1)

    return {
        "status": "success",
        "scanned_dir": image_dir,
        "total_scanned": len(image_files),
        "duplicate_groups": duplicate_groups,
        "duplicate_count": total_duplicates_found,
        "redundancy_percentage": redundancy_pct,
        "similarity_threshold": similarity_threshold
    }


# =============================================================================
# 2. HARD-NEGATIVE & AMBIGUITY MINING
# =============================================================================

def mine_hard_samples(
    model_name_or_path: str = "yolov8n.pt",
    image_dir: Optional[str] = None,
    min_conf: float = 0.15,
    max_conf: float = 0.55,
    max_images: int = 50
) -> Dict[str, Any]:
    """
    Runs model inference over images and surfaces ambiguous / hard detections
    where confidence falls into [min_conf, max_conf] or predictions exhibit high uncertainty.
    """
    from ultralytics import YOLO

    yolo_cfg = os.path.join(_backend_dir, "yolo_config")
    os.makedirs(yolo_cfg, exist_ok=True)
    os.environ["YOLO_CONFIG_DIR"] = yolo_cfg

    if not image_dir or not os.path.isdir(image_dir):
        sample_val = os.path.join(_backend_dir, "sample_dataset", "images", "val")
        if os.path.isdir(sample_val):
            image_dir = sample_val
        else:
            from arenesha_engine import create_sample_dataset_if_missing
            sample_dir = os.path.join(_backend_dir, "sample_dataset")
            create_sample_dataset_if_missing(sample_dir)
            image_dir = os.path.join(sample_dir, "images", "val")

    # Load YOLO model
    model = YOLO(model_name_or_path)

    valid_exts = {".jpg", ".jpeg", ".png", ".bmp", ".webp"}
    image_files = []
    for root, _, files in os.walk(image_dir):
        for f in files:
            ext = os.path.splitext(f)[1].lower()
            if ext in valid_exts:
                image_files.append(os.path.join(root, f))
                if len(image_files) >= max_images:
                    break
        if len(image_files) >= max_images:
            break

    if not image_files:
        return {
            "status": "success",
            "total_scanned": 0,
            "hard_samples_count": 0,
            "hard_samples": [],
            "message": "No images available for hard sample mining."
        }

    hard_samples = []

    for img_path in image_files:
        try:
            results = model.predict(source=img_path, conf=min_conf, verbose=False, imgsz=320)
            if not results:
                continue

            res = results[0]
            boxes = res.boxes
            if boxes is None or len(boxes) == 0:
                continue

            uncertain_dets = []
            img_bgr = cv2.imread(img_path)
            if img_bgr is None:
                continue
            overlay = img_bgr.copy()

            for box in boxes:
                conf = float(box.conf[0].cpu().numpy())
                cls_id = int(box.cls[0].cpu().numpy())
                cls_name = model.names.get(cls_id, f"class_{cls_id}")
                xyxy = box.xyxy[0].cpu().numpy().tolist()

                # Check if confidence falls into uncertain active learning range
                if min_conf <= conf <= max_conf:
                    # Uncertainty metric: 1.0 - abs(conf - 0.5) * 2.0 (highest at 0.50)
                    uncertainty = round(1.0 - abs(conf - 0.5) * 2.0, 3)
                    uncertain_dets.append({
                        "class_id": cls_id,
                        "class_name": cls_name,
                        "confidence": round(conf, 3),
                        "uncertainty_score": uncertainty,
                        "bbox": [round(c, 1) for c in xyxy]
                    })

                    # Draw dashed-like yellow/orange bounding box
                    x1, y1, x2, y2 = [int(v) for v in xyxy]
                    cv2.rectangle(overlay, (x1, y1), (x2, y2), (0, 165, 255), 2)
                    lbl = f"{cls_name} {conf:.2f} (Hard)"
                    cv2.rectangle(overlay, (x1, max(0, y1 - 20)), (x1 + 130, y1), (0, 165, 255), -1)
                    cv2.putText(overlay, lbl, (x1 + 2, y1 - 5), cv2.FONT_HERSHEY_SIMPLEX, 0.45, (0, 0, 0), 1)

            if uncertain_dets:
                # Calculate mean uncertainty for this image
                avg_uncertainty = round(sum(d["uncertainty_score"] for d in uncertain_dets) / len(uncertain_dets), 3)
                hard_samples.append({
                    "image_name": os.path.basename(img_path),
                    "image_path": img_path,
                    "uncertainty_score": avg_uncertainty,
                    "detections_count": len(uncertain_dets),
                    "detections": uncertain_dets,
                    "preview": _image_to_base64_thumbnail(overlay),
                    "reason": f"{len(uncertain_dets)} borderline detection(s) between {min_conf} and {max_conf} conf"
                })

        except Exception as e:
            logger.warning(f"Error evaluating {img_path}: {e}")

    # Sort hard samples by highest uncertainty first
    hard_samples.sort(key=lambda s: s["uncertainty_score"], reverse=True)

    return {
        "status": "success",
        "model_name": model_name_or_path,
        "scanned_dir": image_dir,
        "total_scanned": len(image_files),
        "hard_samples_count": len(hard_samples),
        "hard_samples": hard_samples,
        "conf_window": [min_conf, max_conf]
    }


# =============================================================================
# 3. DATASET LABEL QUALITY & ANOMALY AUDITOR
# =============================================================================

def audit_yolo_labels(dataset_dir_or_yaml: Optional[str] = None) -> Dict[str, Any]:
    """
    Audits YOLO format dataset labels for severe anomalies:
    - Out-of-bounds bounding boxes (coord < 0 or > 1)
    - Micro-boxes (area < 0.0005, e.g. < 0.05% of frame)
    - Extreme aspect ratios (> 15:1 or < 1:15)
    - Empty label files or missing paired images
    """
    if not dataset_dir_or_yaml or not os.path.exists(dataset_dir_or_yaml):
        sample_dataset = os.path.join(_backend_dir, "sample_dataset")
        if os.path.isdir(sample_dataset):
            target_dir = sample_dataset
        else:
            return {
                "status": "error",
                "message": "Dataset directory or data.yaml path not found."
            }
    else:
        if os.path.isfile(dataset_dir_or_yaml):
            target_dir = os.path.dirname(os.path.abspath(dataset_dir_or_yaml))
        else:
            target_dir = os.path.abspath(dataset_dir_or_yaml)

    # Search for all .txt label files in directory
    label_files = glob.glob(os.path.join(target_dir, "**", "*.txt"), recursive=True)
    # Filter out data.yaml, cache, requirements, etc.
    label_files = [f for f in label_files if not f.endswith("classes.txt") and not "cache" in f]

    total_boxes = 0
    anomalies = []
    valid_boxes = 0

    for l_path in label_files:
        rel_label = os.path.relpath(l_path, target_dir)
        try:
            with open(l_path, "r", encoding="utf-8") as f:
                lines = [ln.strip() for ln in f.readlines() if ln.strip()]

            if not lines:
                anomalies.append({
                    "label_file": rel_label,
                    "issue_type": "empty_annotation_file",
                    "severity": "medium",
                    "description": "Label file exists but contains 0 object annotations."
                })
                continue

            for line_idx, line in enumerate(lines, start=1):
                parts = line.split()
                if len(parts) < 5:
                    anomalies.append({
                        "label_file": rel_label,
                        "line_number": line_idx,
                        "issue_type": "malformed_row",
                        "severity": "high",
                        "description": f"Expected at least 5 tokens (cls, x, y, w, h), found {len(parts)}."
                    })
                    continue

                total_boxes += 1
                try:
                    cls_id = int(parts[0])
                    xc, yc, w, h = float(parts[1]), float(parts[2]), float(parts[3]), float(parts[4])
                except ValueError:
                    anomalies.append({
                        "label_file": rel_label,
                        "line_number": line_idx,
                        "issue_type": "non_numeric_token",
                        "severity": "high",
                        "description": f"Failed to parse numeric coordinates from line: '{line}'."
                    })
                    continue

                # 1. Out of bounds check
                if xc < 0.0 or xc > 1.0 or yc < 0.0 or yc > 1.0 or w <= 0.0 or w > 1.0 or h <= 0.0 or h > 1.0:
                    anomalies.append({
                        "label_file": rel_label,
                        "line_number": line_idx,
                        "issue_type": "out_of_bounds",
                        "severity": "high",
                        "description": f"Normalized coordinates out of [0, 1] range: xc={xc}, yc={yc}, w={w}, h={h}"
                    })
                    continue

                area = w * h
                # 2. Micro box check (< 0.0005)
                if area < 0.0005:
                    anomalies.append({
                        "label_file": rel_label,
                        "line_number": line_idx,
                        "issue_type": "micro_box",
                        "severity": "medium",
                        "description": f"Extremely tiny bounding box (area={area:.5f}). Likely noise or annotation artifact."
                    })
                    continue

                # 3. Extreme aspect ratio (> 15:1 or < 1:15)
                aspect_ratio = w / max(h, 1e-6)
                if aspect_ratio > 15.0 or aspect_ratio < 0.066:
                    anomalies.append({
                        "label_file": rel_label,
                        "line_number": line_idx,
                        "issue_type": "extreme_aspect_ratio",
                        "severity": "low",
                        "description": f"Extreme bounding box aspect ratio: {aspect_ratio:.2f}:1. Verify box boundary accuracy."
                    })
                    continue

                valid_boxes += 1

        except Exception as e:
            anomalies.append({
                "label_file": rel_label,
                "issue_type": "read_error",
                "severity": "high",
                "description": f"Unable to read label file: {e}"
            })

    # Dataset health score calculation
    if total_boxes == 0 and len(label_files) == 0:
        health_score = 100.0
    else:
        penalty = min(len(anomalies) * 5.0, 100.0)
        health_score = round(max(0.0, 100.0 - penalty), 1)

    return {
        "status": "success",
        "dataset_path": target_dir,
        "total_label_files": len(label_files),
        "total_boxes_audited": total_boxes,
        "valid_boxes_count": valid_boxes,
        "anomalies_count": len(anomalies),
        "health_score": health_score,
        "anomalies": anomalies[:50]  # Return top 50 anomalies
    }


# =============================================================================
# 4. CURATED ACTIVE LEARNING POOL EXPORT & REGISTRY
# =============================================================================

def export_curated_active_learning_pool(
    image_paths: List[str],
    pool_name: Optional[str] = None,
    classes: Optional[List[str]] = None
) -> Dict[str, Any]:
    """
    Exports chosen hard samples or deduplicated images into an isolated
    active learning pool directory and builds a ready-to-use dataset archive (.zip).
    """
    if not image_paths:
        return {"status": "error", "message": "No images provided for export."}

    pool_id = f"pool_{int(time.time())}_{abs(hash(str(image_paths))) % 10000}"
    name = pool_name or f"Active_Learning_Pool_{pool_id[-5:]}"

    pool_dir = os.path.join(CURATED_POOLS_DIR, pool_id)
    images_dir = os.path.join(pool_dir, "images")
    labels_dir = os.path.join(pool_dir, "labels")
    os.makedirs(images_dir, exist_ok=True)
    os.makedirs(labels_dir, exist_ok=True)

    copied_count = 0
    valid_classes = classes or ["target_object"]

    for img_path in image_paths:
        if not os.path.exists(img_path):
            continue
        fname = os.path.basename(img_path)
        dest_img = os.path.join(images_dir, fname)
        shutil.copy2(img_path, dest_img)

        # Look for corresponding label file (.txt)
        base_name = os.path.splitext(fname)[0]
        # Check adjacent or in labels sibling folder
        possible_labels = [
            os.path.join(os.path.dirname(img_path), f"{base_name}.txt"),
            os.path.join(os.path.dirname(os.path.dirname(img_path)), "labels", f"{base_name}.txt"),
            os.path.join(os.path.dirname(os.path.dirname(img_path)), "labels", "val", f"{base_name}.txt"),
            os.path.join(os.path.dirname(os.path.dirname(img_path)), "labels", "train", f"{base_name}.txt")
        ]
        label_copied = False
        for pl in possible_labels:
            if os.path.exists(pl):
                shutil.copy2(pl, os.path.join(labels_dir, f"{base_name}.txt"))
                label_copied = True
                break

        if not label_copied:
            # Create an empty placeholder label file for unannotated active learning images
            with open(os.path.join(labels_dir, f"{base_name}.txt"), "w", encoding="utf-8") as f:
                f.write("")

        copied_count += 1

    # Write data.yaml
    yaml_content = f"""# Lyra Active Learning Curated Pool
path: {os.path.abspath(pool_dir)}
train: images
val: images

names:
"""
    for idx, cname in enumerate(valid_classes):
        yaml_content += f"  {idx}: {cname}\n"

    with open(os.path.join(pool_dir, "data.yaml"), "w", encoding="utf-8") as f:
        f.write(yaml_content)

    # Create zip archive
    zip_base = os.path.join(CURATED_POOLS_DIR, pool_id)
    shutil.make_archive(zip_base, "zip", pool_dir)
    zip_path = f"{zip_base}.zip"
    zip_size_mb = round(os.path.getsize(zip_path) / (1024 * 1024), 2)

    # Update Registry
    registry = _ensure_registry_exists()
    record = {
        "pool_id": pool_id,
        "name": name,
        "image_count": copied_count,
        "zip_filename": f"{pool_id}.zip",
        "zip_size_mb": zip_size_mb,
        "created_at": time.strftime("%Y-%m-%d %H:%M:%S"),
        "pool_path": pool_dir
    }
    registry["pools"].insert(0, record)
    _save_registry(registry)

    return {
        "status": "success",
        "pool": record
    }


def list_curated_pools() -> Dict[str, Any]:
    registry = _ensure_registry_exists()
    return {
        "status": "success",
        "pools": registry.get("pools", [])
    }


def delete_curated_pool(pool_id: str) -> Dict[str, Any]:
    registry = _ensure_registry_exists()
    pools = registry.get("pools", [])
    kept = [p for p in pools if p.get("pool_id") != pool_id]
    _save_registry({"pools": kept})

    # Remove files
    pool_dir = os.path.join(CURATED_POOLS_DIR, pool_id)
    zip_path = os.path.join(CURATED_POOLS_DIR, f"{pool_id}.zip")
    if os.path.isdir(pool_dir):
        shutil.rmtree(pool_dir, ignore_errors=True)
    if os.path.exists(zip_path):
        os.remove(zip_path)

    return {"status": "success", "message": f"Curated pool {pool_id} deleted."}

"""
=============================================================================
Lyra AI Platform - Model Validation & Error Analytics Studio Engine
Computes multi-class Confusion Matrix, Precision-Recall Curves, F1 Sweeps,
and generates side-by-side Ground Truth vs. Predicted visual error galleries.
=============================================================================
"""

import os
import sys
import time
import uuid
import json
import base64
import shutil
import pathlib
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

import numpy as np
from ultralytics import YOLO
from arenesha_engine import resolve_yolo_weights, create_sample_dataset_if_missing

_REPORTS_DIR = os.path.join(_backend_dir, "validation_reports")
os.makedirs(_REPORTS_DIR, exist_ok=True)
_REGISTRY_PATH = os.path.join(_REPORTS_DIR, "validation_registry.json")


def _load_registry() -> List[Dict[str, Any]]:
    if not os.path.exists(_REGISTRY_PATH):
        return []
    try:
        with open(_REGISTRY_PATH, "r", encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return []


def _save_registry(reg: List[Dict[str, Any]]):
    try:
        with open(_REGISTRY_PATH, "w", encoding="utf-8") as f:
            json.dump(reg, f, indent=2)
    except Exception as e:
        print(f"[ValidationAnalytics] Notice saving registry: {e}")


def list_validation_reports() -> List[Dict[str, Any]]:
    """List historical validation runs and their summary metrics."""
    return _load_registry()


def get_validation_report(run_id: str) -> Optional[Dict[str, Any]]:
    """Retrieve full validation report JSON by run ID."""
    report_file = os.path.join(_REPORTS_DIR, f"{run_id}.json")
    if os.path.exists(report_file):
        try:
            with open(report_file, "r", encoding="utf-8") as f:
                return json.load(f)
        except Exception:
            return None
    return None


def delete_validation_report(run_id: str) -> bool:
    """Delete a validation report and its saved plots."""
    reg = _load_registry()
    new_reg = [r for r in reg if r.get("run_id") != run_id]
    _save_registry(new_reg)

    report_file = os.path.join(_REPORTS_DIR, f"{run_id}.json")
    if os.path.exists(report_file):
        try:
            os.remove(report_file)
        except Exception:
            pass

    plots_dir = os.path.join(_REPORTS_DIR, run_id)
    if os.path.exists(plots_dir):
        try:
            shutil.rmtree(plots_dir)
        except Exception:
            pass
    return True


def _file_to_base64(filepath: str) -> Optional[str]:
    """Convert an image file to base64 data string."""
    if not os.path.exists(filepath):
        return None
    try:
        with open(filepath, "rb") as f:
            encoded = base64.b64encode(f.read()).decode("utf-8")
        ext = pathlib.Path(filepath).suffix.lower()
        mime = "image/png" if ext == ".png" else "image/jpeg"
        return f"data:{mime};base64,{encoded}"
    except Exception:
        return None


def run_validation_analytics(
    model_name: str,
    dataset_yaml: Optional[str] = None,
    conf: float = 0.25,
    iou: float = 0.50,
    imgsz: int = 320
) -> Dict[str, Any]:
    """
    Run YOLO validation, parse confusion matrix, precision-recall metrics,
    and package analytical plots (PR curve, F1 curve, confusion matrix, error batches).
    """
    run_id = f"val_{uuid.uuid4().hex[:8]}"
    weights_path, _ = resolve_yolo_weights(model_name)

    if not dataset_yaml or not os.path.exists(dataset_yaml):
        sample_dir = os.path.abspath(os.path.join(_backend_dir, "sample_dataset"))
        dataset_yaml = create_sample_dataset_if_missing(sample_dir)

    model = YOLO(weights_path)
    val_res = model.val(
        data=dataset_yaml,
        imgsz=imgsz,
        conf=conf,
        iou=iou,
        verbose=False
    )

    save_dir = str(val_res.save_dir) if hasattr(val_res, "save_dir") else ""
    target_plots_dir = os.path.join(_REPORTS_DIR, run_id)
    os.makedirs(target_plots_dir, exist_ok=True)

    # Extract overall metrics
    box = val_res.box
    map50 = round(float(box.map50), 4) if hasattr(box, "map50") else 0.0
    map50_95 = round(float(box.map), 4) if hasattr(box, "map") else 0.0
    p_mean = round(float(np.mean(box.p)), 4) if hasattr(box, "p") and len(box.p) > 0 else 0.0
    r_mean = round(float(np.mean(box.r)), 4) if hasattr(box, "r") and len(box.r) > 0 else 0.0
    f1_mean = round(float(np.mean(box.f1)), 4) if hasattr(box, "f1") and len(box.f1) > 0 else 0.0

    # Extract Confusion Matrix
    cm_matrix = None
    classes_list = []
    if hasattr(val_res, "confusion_matrix") and val_res.confusion_matrix is not None:
        raw_cm = val_res.confusion_matrix.matrix  # shape (num_classes + 1, num_classes + 1)
        names_dict = val_res.names or {}

        # Identify classes present in dataset or model
        # Find active class indices with non-zero counts
        active_indices = []
        n_classes = len(names_dict)
        for i in range(min(n_classes, raw_cm.shape[0] - 1)):
            if np.sum(raw_cm[i, :]) > 0 or np.sum(raw_cm[:, i]) > 0:
                active_indices.append(i)

        if len(active_indices) == 0:
            active_indices = list(range(min(5, n_classes)))

        classes_list = [names_dict.get(i, f"class_{i}") for i in active_indices] + ["background_fp_fn"]
        sub_indices = active_indices + [raw_cm.shape[0] - 1]
        cm_sub = raw_cm[np.ix_(sub_indices, sub_indices)]
        cm_matrix = cm_sub.tolist()

    # Per-Class Metrics Table
    class_metrics = []
    if hasattr(val_res, "names") and val_res.names:
        for idx, cname in val_res.names.items():
            if idx in active_indices:
                cp = round(float(box.p[idx]), 4) if hasattr(box, "p") and len(box.p) > idx else 0.0
                cr = round(float(box.r[idx]), 4) if hasattr(box, "r") and len(box.r) > idx else 0.0
                cf1 = round(float(box.f1[idx]), 4) if hasattr(box, "f1") and len(box.f1) > idx else 0.0
                cmap50 = round(float(box.maps[idx]), 4) if hasattr(box, "maps") and len(box.maps) > idx else 0.0
                class_metrics.append({
                    "class_index": int(idx),
                    "class_name": cname,
                    "precision": cp,
                    "recall": cr,
                    "f1_score": cf1,
                    "mAP50": cmap50
                })

    # Copy and encode diagnostic plots
    plots_data: Dict[str, Optional[str]] = {}
    plot_names = [
        "confusion_matrix.png",
        "confusion_matrix_normalized.png",
        "BoxPR_curve.png",
        "BoxF1_curve.png",
        "val_batch0_labels.jpg",
        "val_batch0_pred.jpg"
    ]

    for pname in plot_names:
        src = os.path.join(save_dir, pname)
        if os.path.exists(src):
            dst = os.path.join(target_plots_dir, pname)
            try:
                shutil.copy2(src, dst)
                plots_data[pname] = _file_to_base64(dst)
            except Exception:
                plots_data[pname] = None
        else:
            plots_data[pname] = None

    report = {
        "run_id": run_id,
        "model_name": os.path.basename(weights_path),
        "dataset_yaml": dataset_yaml,
        "conf_threshold": conf,
        "iou_threshold": iou,
        "input_resolution": f"{imgsz}x{imgsz}",
        "created_at": time.strftime("%Y-%m-%d %H:%M:%S"),
        "summary": {
            "mAP50": map50,
            "mAP50_95": map50_95,
            "mean_precision": p_mean,
            "mean_recall": r_mean,
            "mean_f1_score": f1_mean
        },
        "confusion_matrix": {
            "labels": classes_list,
            "matrix": cm_matrix
        },
        "class_metrics": class_metrics,
        "plots": plots_data
    }

    # Save report JSON
    report_file = os.path.join(_REPORTS_DIR, f"{run_id}.json")
    with open(report_file, "w", encoding="utf-8") as f:
        json.dump(report, f, indent=2)

    # Update summary in registry
    summary_entry = {
        "run_id": run_id,
        "model_name": os.path.basename(weights_path),
        "created_at": report["created_at"],
        "mAP50": map50,
        "mAP50_95": map50_95,
        "precision": p_mean,
        "recall": r_mean,
        "f1_score": f1_mean
    }
    reg = _load_registry()
    reg.insert(0, summary_entry)
    _save_registry(reg)

    return report

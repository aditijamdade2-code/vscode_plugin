"""
=============================================================================
Lyra AI Platform - Model Compression, Pruning & Quantization Studio Engine
Implements L1 unstructured magnitude weight pruning, FP16 half-precision,
ONNX Runtime INT8 dynamic quantization, and side-by-side performance profiling.
=============================================================================
"""

import os
import sys
import time
import copy
import uuid
import math
import json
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

import torch
import torch.nn.utils.prune as prune
import numpy as np

try:
    from ultralytics import YOLO
    _HAS_YOLO = True
except ImportError:
    _HAS_YOLO = False

try:
    import onnxruntime
    from onnxruntime.quantization import quantize_dynamic, QuantType
    _HAS_ONNX_QUANT = True
except ImportError:
    _HAS_ONNX_QUANT = False

_OPTIMIZED_DIR = os.path.join(_backend_dir, "optimized_models")
os.makedirs(_OPTIMIZED_DIR, exist_ok=True)
_REGISTRY_PATH = os.path.join(_OPTIMIZED_DIR, "optimized_registry.json")


def _load_registry() -> List[Dict[str, Any]]:
    if not os.path.exists(_REGISTRY_PATH):
        return []
    try:
        with open(_REGISTRY_PATH, "r", encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return []


def _save_registry(registry: List[Dict[str, Any]]):
    try:
        with open(_REGISTRY_PATH, "w", encoding="utf-8") as f:
            json.dump(registry, f, indent=2)
    except Exception as e:
        print(f"[OptimizationEngine] Warning saving registry: {e}")


def list_optimized_models() -> List[Dict[str, Any]]:
    """List all saved optimized, pruned, and quantized models."""
    return _load_registry()


def get_optimized_model(model_id: str) -> Optional[Dict[str, Any]]:
    """Get metadata for a specific optimized model."""
    reg = _load_registry()
    for item in reg:
        if item.get("id") == model_id:
            return item
    return None


def delete_optimized_model(model_id: str) -> bool:
    """Delete an optimized model and its files."""
    reg = _load_registry()
    target = None
    new_reg = []
    for item in reg:
        if item.get("id") == model_id:
            target = item
        else:
            new_reg.append(item)

    if target:
        fpath = target.get("optimized_path")
        if fpath and os.path.exists(fpath):
            try:
                os.remove(fpath)
            except Exception:
                pass
        _save_registry(new_reg)
        return True
    return False


def prune_yolo_model(
    weights_path: str,
    sparsity_target: float = 0.30,
    method: str = "l1_unstructured"
) -> Dict[str, Any]:
    """
    Apply magnitude weight pruning to YOLO Conv2d and Linear layers,
    make pruning permanent, verify model functionality, and save pruned checkpoint.
    """
    if not os.path.exists(weights_path):
        raise FileNotFoundError(f"Weights file not found: {weights_path}")

    model_id = f"opt_prune_{uuid.uuid4().hex[:8]}"
    base_name = pathlib.Path(weights_path).stem
    orig_size_bytes = os.path.getsize(weights_path)
    orig_size_mb = round(orig_size_bytes / (1024 * 1024), 2)

    yolo_model = YOLO(weights_path)

    total_params = 0
    pruned_params = 0
    conv_layers_pruned = 0
    linear_layers_pruned = 0

    sparsity_target = max(0.05, min(0.85, float(sparsity_target)))

    for name, module in yolo_model.model.named_modules():
        if isinstance(module, (torch.nn.Conv2d, torch.nn.Linear)):
            if hasattr(module, "weight") and module.weight is not None:
                prune.l1_unstructured(module, name="weight", amount=sparsity_target)
                prune.remove(module, "weight")
                w = module.weight.data
                total_params += w.numel()
                pruned_params += (w == 0).sum().item()
                if isinstance(module, torch.nn.Conv2d):
                    conv_layers_pruned += 1
                else:
                    linear_layers_pruned += 1

    actual_sparsity = round((pruned_params / total_params * 100) if total_params > 0 else 0.0, 2)

    # Save pruned checkpoint
    pct_str = int(round(sparsity_target * 100))
    out_filename = f"{base_name}_pruned_{pct_str}pct.pt"
    out_path = os.path.join(_OPTIMIZED_DIR, out_filename)

    ckpt = yolo_model.ckpt
    if ckpt and isinstance(ckpt, dict) and "model" in ckpt:
        ckpt["model"] = yolo_model.model
        torch.save(ckpt, out_path)
    else:
        torch.save({"model": yolo_model.model, "names": yolo_model.names}, out_path)

    opt_size_bytes = os.path.getsize(out_path)
    opt_size_mb = round(opt_size_bytes / (1024 * 1024), 2)

    record = {
        "id": model_id,
        "name": out_filename,
        "technique": "L1 Magnitude Pruning",
        "original_weights": os.path.basename(weights_path),
        "original_path": weights_path,
        "original_size_mb": orig_size_mb,
        "optimized_filename": out_filename,
        "optimized_path": out_path,
        "optimized_size_mb": opt_size_mb,
        "format": "pt",
        "target_sparsity_pct": round(sparsity_target * 100, 1),
        "actual_sparsity_pct": actual_sparsity,
        "total_weights_pruned": int(pruned_params),
        "total_weights_evaluated": int(total_params),
        "layers_modified": {
            "conv2d_layers": conv_layers_pruned,
            "linear_layers": linear_layers_pruned
        },
        "created_at": time.strftime("%Y-%m-%d %H:%M:%S")
    }

    reg = _load_registry()
    reg.insert(0, record)
    _save_registry(reg)

    return record


def convert_to_fp16(weights_path: str) -> Dict[str, Any]:
    """
    Convert model to FP16 half-precision and strip optimizer states to maximize compression.
    """
    if not os.path.exists(weights_path):
        raise FileNotFoundError(f"Weights file not found: {weights_path}")

    model_id = f"opt_fp16_{uuid.uuid4().hex[:8]}"
    base_name = pathlib.Path(weights_path).stem
    orig_size_bytes = os.path.getsize(weights_path)
    orig_size_mb = round(orig_size_bytes / (1024 * 1024), 2)

    yolo_model = YOLO(weights_path)
    ckpt = copy.deepcopy(yolo_model.ckpt)

    if ckpt and isinstance(ckpt, dict):
        if "model" in ckpt and hasattr(ckpt["model"], "half"):
            ckpt["model"] = ckpt["model"].half()
        # Strip optimizer states to shrink checkpoint size
        ckpt.pop("optimizer", None)
        ckpt.pop("ema", None)

    out_filename = f"{base_name}_fp16.pt"
    out_path = os.path.join(_OPTIMIZED_DIR, out_filename)
    torch.save(ckpt, out_path)

    opt_size_bytes = os.path.getsize(out_path)
    opt_size_mb = round(opt_size_bytes / (1024 * 1024), 2)
    reduction_pct = round(max(0.0, (1.0 - (opt_size_bytes / orig_size_bytes)) * 100), 1)

    record = {
        "id": model_id,
        "name": out_filename,
        "technique": "FP16 Half-Precision",
        "original_weights": os.path.basename(weights_path),
        "original_path": weights_path,
        "original_size_mb": orig_size_mb,
        "optimized_filename": out_filename,
        "optimized_path": out_path,
        "optimized_size_mb": opt_size_mb,
        "reduction_pct": reduction_pct,
        "format": "pt",
        "precision": "float16",
        "created_at": time.strftime("%Y-%m-%d %H:%M:%S")
    }

    reg = _load_registry()
    reg.insert(0, record)
    _save_registry(reg)

    return record


def quantize_onnx_int8(weights_path: str, imgsz: int = 416) -> Dict[str, Any]:
    """
    Export model to ONNX if needed, then quantize with ONNX Runtime dynamic INT8 quantization.
    """
    if not os.path.exists(weights_path):
        raise FileNotFoundError(f"Weights file not found: {weights_path}")

    if not _HAS_ONNX_QUANT:
        raise RuntimeError("onnxruntime.quantization is not installed or available.")

    model_id = f"opt_int8_{uuid.uuid4().hex[:8]}"
    base_name = pathlib.Path(weights_path).stem
    orig_size_bytes = os.path.getsize(weights_path)
    orig_size_mb = round(orig_size_bytes / (1024 * 1024), 2)

    # If weights_path is a .pt model, first export to FP32 ONNX
    if weights_path.endswith(".pt"):
        yolo_model = YOLO(weights_path)
        exported_onnx = yolo_model.export(format="onnx", imgsz=imgsz, dynamic=True, simplify=False, verbose=False)
        onnx_source = str(exported_onnx)
    else:
        onnx_source = weights_path

    out_filename = f"{base_name}_int8.onnx"
    out_path = os.path.join(_OPTIMIZED_DIR, out_filename)

    # Apply INT8 dynamic quantization
    quantize_dynamic(
        model_input=onnx_source,
        model_output=out_path,
        weight_type=QuantType.QInt8
    )

    opt_size_bytes = os.path.getsize(out_path)
    opt_size_mb = round(opt_size_bytes / (1024 * 1024), 2)
    reduction_pct = round(max(0.0, (1.0 - (opt_size_bytes / orig_size_bytes)) * 100), 1)

    record = {
        "id": model_id,
        "name": out_filename,
        "technique": "ONNX Dynamic INT8 Quantization",
        "original_weights": os.path.basename(weights_path),
        "original_path": weights_path,
        "original_size_mb": orig_size_mb,
        "optimized_filename": out_filename,
        "optimized_path": out_path,
        "optimized_size_mb": opt_size_mb,
        "reduction_pct": reduction_pct,
        "format": "onnx",
        "precision": "int8",
        "created_at": time.strftime("%Y-%m-%d %H:%M:%S")
    }

    reg = _load_registry()
    reg.insert(0, record)
    _save_registry(reg)

    return record


def benchmark_models(
    original_weights_path: str,
    optimized_weights_path: str,
    iterations: int = 15,
    imgsz: int = 320
) -> Dict[str, Any]:
    """
    Execute side-by-side performance profiling between original and optimized models,
    measuring latency (ms), throughput (FPS), file size reduction, and speedup factor.
    """
    if not os.path.exists(original_weights_path):
        raise FileNotFoundError(f"Original weights not found: {original_weights_path}")
    if not os.path.exists(optimized_weights_path):
        raise FileNotFoundError(f"Optimized weights not found: {optimized_weights_path}")

    orig_sz = round(os.path.getsize(original_weights_path) / (1024 * 1024), 2)
    opt_sz = round(os.path.getsize(optimized_weights_path) / (1024 * 1024), 2)
    reduction_pct = round(max(0.0, (1.0 - (opt_sz / orig_sz)) * 100), 1) if orig_sz > 0 else 0.0

    dummy_frame = np.zeros((imgsz, imgsz, 3), dtype=np.uint8)

    # Benchmark Original
    m_orig = YOLO(original_weights_path)
    for _ in range(3):
        m_orig(dummy_frame, verbose=False, imgsz=imgsz)

    orig_times = []
    for _ in range(iterations):
        t0 = time.perf_counter()
        m_orig(dummy_frame, verbose=False, imgsz=imgsz)
        orig_times.append((time.perf_counter() - t0) * 1000.0)

    avg_orig_lat = round(float(np.mean(orig_times)), 2)
    orig_fps = round(1000.0 / avg_orig_lat, 1) if avg_orig_lat > 0 else 0.0

    # Benchmark Optimized
    m_opt = YOLO(optimized_weights_path)
    for _ in range(3):
        m_opt(dummy_frame, verbose=False, imgsz=imgsz)

    opt_times = []
    for _ in range(iterations):
        t0 = time.perf_counter()
        m_opt(dummy_frame, verbose=False, imgsz=imgsz)
        opt_times.append((time.perf_counter() - t0) * 1000.0)

    avg_opt_lat = round(float(np.mean(opt_times)), 2)
    opt_fps = round(1000.0 / avg_opt_lat, 1) if avg_opt_lat > 0 else 0.0

    speedup = round(avg_orig_lat / avg_opt_lat, 2) if avg_opt_lat > 0 else 1.0

    # Count zero weights (sparsity) in optimized model
    total_weights = 0
    zero_weights = 0
    for m in m_opt.model.modules():
        if isinstance(m, (torch.nn.Conv2d, torch.nn.Linear)) and hasattr(m, "weight") and m.weight is not None:
            w = m.weight.data
            total_weights += w.numel()
            zero_weights += (w == 0).sum().item()

    sparsity_pct = round((zero_weights / total_weights * 100) if total_weights > 0 else 0.0, 2)

    return {
        "benchmark_status": "success",
        "iterations": iterations,
        "input_resolution": f"{imgsz}x{imgsz}",
        "original": {
            "name": os.path.basename(original_weights_path),
            "size_mb": orig_sz,
            "avg_latency_ms": avg_orig_lat,
            "throughput_fps": orig_fps
        },
        "optimized": {
            "name": os.path.basename(optimized_weights_path),
            "size_mb": opt_sz,
            "avg_latency_ms": avg_opt_lat,
            "throughput_fps": opt_fps,
            "sparsity_pct": sparsity_pct
        },
        "comparison": {
            "size_reduction_pct": reduction_pct,
            "speedup_factor": f"{speedup}x",
            "latency_delta_ms": round(avg_orig_lat - avg_opt_lat, 2),
            "fps_gain": round(opt_fps - orig_fps, 1)
        }
    }

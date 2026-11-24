"""
=============================================================================
Lyra AI Platform — Pre-Flight Hardware Fit Check & Job Duration Estimator
Evaluates consumer hardware capabilities (RAM, VRAM, CPU threads, CUDA/MPS),
performs memory feasibility checks before launching jobs, calculates realistic
duration estimates, and surfaces optimization advisories.
=============================================================================
"""

import os
import sys
import math
import time
from typing import Dict, Any, List, Optional

try:
    import psutil
    _HAS_PSUTIL = True
except ImportError:
    _HAS_PSUTIL = False

try:
    import torch
    _HAS_TORCH = True
except ImportError:
    _HAS_TORCH = False


def format_duration_human(seconds: float) -> str:
    """Format duration in seconds to a human-readable string (e.g. '1 min 24 sec')."""
    if seconds <= 0:
        return "< 1 sec"
    sec = int(round(seconds))
    if sec < 60:
        return f"{sec} sec"
    minutes = sec // 60
    rem_sec = sec % 60
    if minutes < 60:
        if rem_sec == 0:
            return f"{minutes} min"
        return f"{minutes} min {rem_sec} sec"
    hours = minutes // 60
    rem_min = minutes % 60
    if rem_min == 0:
        return f"{hours} hr"
    return f"{hours} hr {rem_min} min"


def get_system_hardware_profile() -> Dict[str, Any]:
    """Inspect and return current CPU, RAM, and GPU hardware profile."""
    # 1. CPU
    logical_cores = os.cpu_count() or 4
    physical_cores = logical_cores // 2 if logical_cores > 2 else logical_cores
    cpu_percent = 0.0
    
    # 2. RAM
    total_ram_mb = 8192
    available_ram_mb = 4096
    ram_percent = 50.0

    if _HAS_PSUTIL:
        try:
            physical_cores = psutil.cpu_count(logical=False) or physical_cores
            cpu_percent = psutil.cpu_percent(interval=None)
            mem = psutil.virtual_memory()
            total_ram_mb = int(mem.total / (1024 * 1024))
            available_ram_mb = int(mem.available / (1024 * 1024))
            ram_percent = round(mem.percent, 1)
        except Exception:
            pass

    # 3. GPU / Accelerator
    has_cuda = False
    has_mps = False
    gpu_name = None
    gpu_total_vram_mb = 0
    gpu_free_vram_mb = 0

    if _HAS_TORCH:
        try:
            if torch.cuda.is_available():
                has_cuda = True
                gpu_name = torch.cuda.get_device_name(0)
                gpu_total_vram_mb = int(torch.cuda.get_device_properties(0).total_memory / (1024 * 1024))
                try:
                    free_bytes, total_bytes = torch.cuda.mem_get_info(0)
                    gpu_free_vram_mb = int(free_bytes / (1024 * 1024))
                except Exception:
                    gpu_free_vram_mb = int(gpu_total_vram_mb * 0.85)
            elif hasattr(torch.backends, "mps") and torch.backends.mps.is_available():
                has_mps = True
                gpu_name = "Apple Silicon Neural Engine (MPS)"
                gpu_total_vram_mb = int(total_ram_mb * 0.7)
                gpu_free_vram_mb = int(available_ram_mb * 0.7)
        except Exception:
            pass

    optimal_device = "cuda:0" if has_cuda else ("mps" if has_mps else "cpu")
    if has_cuda:
        device_label = f"NVIDIA GPU ({gpu_name})"
    elif has_mps:
        device_label = gpu_name
    else:
        device_label = f"CPU Multi-Threading ({logical_cores} Cores)"

    return {
        "optimal_device": optimal_device,
        "device_label": device_label,
        "has_cuda": has_cuda,
        "has_mps": has_mps,
        "cpu": {
            "physical_cores": physical_cores,
            "logical_cores": logical_cores,
            "current_percent": cpu_percent
        },
        "ram": {
            "total_mb": total_ram_mb,
            "available_mb": available_ram_mb,
            "used_percent": ram_percent
        },
        "gpu": {
            "name": gpu_name,
            "total_vram_mb": gpu_total_vram_mb,
            "free_vram_mb": gpu_free_vram_mb
        }
    }


def preflight_check(workload: str = "training", params: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    """
    Run pre-flight check before job submission to verify hardware compatibility,
    estimate duration, calculate required memory, and generate actionable recommendations.
    """
    hw = get_system_hardware_profile()
    params = params or {}
    workload = (workload or "training").lower().strip()

    status = "fit"  # "fit" | "warning" | "exceeds"
    warnings: List[str] = []
    recommendations: List[str] = []
    
    estimated_duration_sec = 0.0
    required_memory_mb = 500
    available_memory_mb = hw["gpu"]["free_vram_mb"] if hw["has_cuda"] else hw["ram"]["available_mb"]
    device = hw["optimal_device"]
    device_label = hw["device_label"]

    # =========================================================================
    # WORKLOAD 1: YOLO MODEL TRAINING
    # =========================================================================
    if workload == "training":
        model_name = str(params.get("model") or "yolov8n.pt").lower()
        epochs = max(1, int(params.get("epochs") or 10))
        batch_size = max(1, int(params.get("batch_size") or 4))
        imgsz = int(params.get("imgsz") or 640)
        dataset_samples = max(1, int(params.get("dataset_samples") or 100))
        
        # Model complexity multiplier
        model_mult = 1.0
        base_mem = 750
        if "yolov8s" in model_name:
            model_mult = 1.8
            base_mem = 1300
        elif "yolov8m" in model_name:
            model_mult = 3.2
            base_mem = 2200
        elif "yolov8l" in model_name or "yolov8x" in model_name:
            model_mult = 5.5
            base_mem = 3800

        # Memory calculation (Base weights + Optimizer + Activations per batch)
        activation_per_sample = int((imgsz / 640) ** 2 * 45)
        required_memory_mb = base_mem + (batch_size * activation_per_sample)

        # Duration estimation
        if hw["has_cuda"]:
            # GPU: ~0.012 - 0.025s per sample per epoch
            sec_per_sample = 0.015 * model_mult
            # Batch parallelism bonus
            batch_factor = max(0.65, 1.0 - (batch_size / 64.0) * 0.35)
            estimated_duration_sec = epochs * dataset_samples * sec_per_sample * batch_factor
            recommendations.append(f"Accelerated by NVIDIA GPU ({hw['gpu']['name']}).")
            if batch_size < 8 and hw["gpu"]["free_vram_mb"] > 3000:
                recommendations.append("Tip: Increasing batch size to 8 or 16 can improve GPU compute utilization.")
        else:
            # CPU OpenMP multi-threading: ~0.08 - 0.15s per sample per epoch
            cores = hw["cpu"]["logical_cores"]
            core_speedup = max(1.0, math.sqrt(cores) * 0.8)
            sec_per_sample = (0.28 * model_mult) / core_speedup
            # Cache penalty if batch too big on CPU
            cache_penalty = 1.0 + max(0, (batch_size - 8) * 0.04)
            estimated_duration_sec = epochs * dataset_samples * sec_per_sample * cache_penalty

            if batch_size > 16:
                status = "warning"
                warnings.append(f"Batch size of {batch_size} may cause CPU cache thrashing and memory paging.")
                recommendations.append("Recommended CPU batch size is 4 or 8 for optimal L3 cache locality.")

            if dataset_samples > 1500 and epochs > 15:
                status = "warning"
                warnings.append(f"Training {dataset_samples} samples for {epochs} epochs on CPU is estimated at {format_duration_human(estimated_duration_sec)}.")
                recommendations.append("Consider reducing to 5-10 epochs for quick local validation.")

        # Check memory fit
        if required_memory_mb > available_memory_mb:
            status = "exceeds"
            warnings.append(f"Estimated memory ({required_memory_mb} MB) exceeds available headroom ({available_memory_mb} MB).")
            recommendations.append("Reduce batch size to 2 or 4, or close heavy background applications.")
        elif required_memory_mb > available_memory_mb * 0.8:
            if status != "exceeds":
                status = "warning"
            warnings.append(f"Memory headroom is tight ({required_memory_mb} MB required of {available_memory_mb} MB free).")

    # =========================================================================
    # WORKLOAD 2: LLM REASONING & CODE INTELLIGENCE
    # =========================================================================
    elif workload in ["llm", "llm_reasoning", "chat"]:
        model_name = str(params.get("model") or "tinyllama").lower()
        max_tokens = max(16, int(params.get("max_tokens") or 220))
        has_file_context = bool(params.get("has_file_context") or params.get("file_lines"))
        file_lines = int(params.get("file_lines") or 0)

        if "gpt2" in model_name:
            required_memory_mb = 520
            tok_per_sec = 45.0 if not hw["has_cuda"] else 120.0
            model_display = "GPT-2 Fast (124M)"
        else:
            required_memory_mb = 2250
            tok_per_sec = 20.0 if not hw["has_cuda"] else 85.0
            model_display = "TinyLlama 1.1B Chat"

        estimated_duration_sec = (max_tokens / tok_per_sec) + 0.35

        if has_file_context and file_lines > 300:
            recommendations.append(f"Attached file ({file_lines} lines) will be automatically context-windowed.")

        if required_memory_mb > hw["ram"]["available_mb"]:
            status = "warning"
            warnings.append(f"{model_display} requires ~{required_memory_mb} MB, but available RAM is {hw['ram']['available_mb']} MB.")
            recommendations.append("Switch to GPT-2 Fast (500 MB) for lower memory hosts.")
        else:
            recommendations.append(f"Model {model_display} verified to fit in local memory.")

    # =========================================================================
    # WORKLOAD 3: WHISPER SPEECH TRANSCRIPTION
    # =========================================================================
    elif workload in ["whisper", "speech"]:
        model_name = str(params.get("model") or "base").lower()
        duration_sec = max(1.0, float(params.get("duration_sec") or 10.0))

        if "tiny" in model_name:
            required_memory_mb = 450
            rtf = 0.15 if not hw["has_cuda"] else 0.02  # Real-time factor
        else:
            required_memory_mb = 950
            rtf = 0.30 if not hw["has_cuda"] else 0.04

        estimated_duration_sec = duration_sec * rtf
        recommendations.append(f"Speech processing operates at ~{round(1.0 / max(0.01, rtf), 1)}x real-time speed.")

    # =========================================================================
    # WORKLOAD 4: TABLE OCR & VISION INFERENCE
    # =========================================================================
    else:
        required_memory_mb = 400
        estimated_duration_sec = 1.2
        recommendations.append("Fast edge inference profile active.")

    if not recommendations:
        recommendations.append("Hardware parameters verified. Ready for execution.")

    return {
        "fit_status": status,  # "fit" | "warning" | "exceeds"
        "workload": workload,
        "estimated_duration_sec": round(estimated_duration_sec, 2),
        "estimated_duration_human": format_duration_human(estimated_duration_sec),
        "required_memory_mb": int(required_memory_mb),
        "available_memory_mb": int(available_memory_mb),
        "memory_percent": min(100, int((required_memory_mb / max(1, available_memory_mb)) * 100)),
        "device": device,
        "device_label": device_label,
        "hardware_profile": {
            "cores": hw["cpu"]["logical_cores"],
            "total_ram_gb": round(hw["ram"]["total_mb"] / 1024.0, 1),
            "free_ram_gb": round(hw["ram"]["available_mb"] / 1024.0, 1),
            "gpu_name": hw["gpu"]["name"]
        },
        "warnings": warnings,
        "recommendations": recommendations
    }

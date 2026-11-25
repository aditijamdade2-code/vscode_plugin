"""
=============================================================================
Lyra AI Platform — Real-Time Hardware Telemetry & Throttle Monitoring Engine
Provides live monitoring of CPU load, RAM usage, NVIDIA CUDA VRAM allocation,
thermal throttle detection, and one-click memory cache purging.
=============================================================================
"""

import os
import sys
import time
import gc
import subprocess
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


def _get_gpu_temperature_and_util() -> Dict[str, Optional[float]]:
    """Query nvidia-smi for GPU temperature and utilization if available."""
    res = {"temperature_c": None, "gpu_util_percent": None}
    if sys.platform == "win32":
        try:
            cmd = "nvidia-smi --query-gpu=temperature.gpu,utilization.gpu --format=csv,noheader,nounits"
            output = subprocess.check_output(cmd, shell=True, stderr=subprocess.DEVNULL, timeout=1.0).decode().strip()
            parts = [p.strip() for p in output.split(",")]
            if len(parts) >= 2:
                res["temperature_c"] = float(parts[0])
                res["gpu_util_percent"] = float(parts[1])
        except Exception:
            pass
    else:
        try:
            output = subprocess.check_output(
                ["nvidia-smi", "--query-gpu=temperature.gpu,utilization.gpu", "--format=csv,noheader,nounits"],
                stderr=subprocess.DEVNULL,
                timeout=1.0
            ).decode().strip()
            parts = [p.strip() for p in output.split(",")]
            if len(parts) >= 2:
                res["temperature_c"] = float(parts[0])
                res["gpu_util_percent"] = float(parts[1])
        except Exception:
            pass
    return res


def get_live_system_telemetry() -> Dict[str, Any]:
    """Inspect and return real-time system performance and hardware telemetry."""
    now = time.time()
    
    # 1. CPU Telemetry
    cpu_percent = 0.0
    per_core_percent: List[float] = []
    if _HAS_PSUTIL:
        try:
            cpu_percent = round(float(psutil.cpu_percent(interval=None)), 1)
            per_core = psutil.cpu_percent(interval=None, percpu=True)
            per_core_percent = [round(float(p), 1) for p in per_core]
        except Exception:
            pass
    logical_cores = os.cpu_count() or 4

    # 2. RAM Telemetry
    ram_total_mb = 8192
    ram_used_mb = 4096
    ram_available_mb = 4096
    ram_percent = 50.0
    if _HAS_PSUTIL:
        try:
            mem = psutil.virtual_memory()
            ram_total_mb = round(mem.total / (1024 * 1024), 1)
            ram_used_mb = round(mem.used / (1024 * 1024), 1)
            ram_available_mb = round(mem.available / (1024 * 1024), 1)
            ram_percent = round(float(mem.percent), 1)
        except Exception:
            pass

    # 3. Python Process Telemetry
    process_ram_mb = 0.0
    active_threads = 1
    if _HAS_PSUTIL:
        try:
            p = psutil.Process(os.getpid())
            process_ram_mb = round(p.memory_info().rss / (1024 * 1024), 1)
            active_threads = p.num_threads()
        except Exception:
            pass

    # 4. GPU / CUDA Telemetry
    cuda_available = False
    gpu_info: Dict[str, Any] = {
        "cuda_available": False,
        "device_count": 0,
        "device_name": "None (CPU Execution Mode)",
        "vram_total_mb": 0.0,
        "vram_allocated_mb": 0.0,
        "vram_reserved_mb": 0.0,
        "vram_free_mb": 0.0,
        "vram_percent": 0.0,
        "temperature_c": None,
        "gpu_util_percent": None
    }

    if _HAS_TORCH:
        try:
            if torch.cuda.is_available():
                cuda_available = True
                gpu_info["cuda_available"] = True
                gpu_info["device_count"] = torch.cuda.device_count()
                gpu_info["device_name"] = torch.cuda.get_device_name(0)

                total_bytes = torch.cuda.get_device_properties(0).total_memory
                alloc_bytes = torch.cuda.memory_allocated(0)
                res_bytes = torch.cuda.memory_reserved(0)

                total_mb = round(total_bytes / (1024 * 1024), 1)
                alloc_mb = round(alloc_bytes / (1024 * 1024), 1)
                res_mb = round(res_bytes / (1024 * 1024), 1)
                free_mb = round((total_bytes - res_bytes) / (1024 * 1024), 1)
                pct = round((res_bytes / max(1, total_bytes)) * 100.0, 1)

                gpu_info["vram_total_mb"] = total_mb
                gpu_info["vram_allocated_mb"] = alloc_mb
                gpu_info["vram_reserved_mb"] = res_mb
                gpu_info["vram_free_mb"] = max(0.0, free_mb)
                gpu_info["vram_percent"] = pct

                extra_gpu = _get_gpu_temperature_and_util()
                gpu_info["temperature_c"] = extra_gpu.get("temperature_c")
                gpu_info["gpu_util_percent"] = extra_gpu.get("gpu_util_percent")
        except Exception:
            pass

    # 5. Pressure & Throttle Analysis
    memory_pressure = "normal"
    throttle_detected = False
    advisories: List[str] = []

    # Check RAM pressure
    if ram_percent >= 90.0:
        memory_pressure = "critical"
        advisories.append("Host RAM pressure critical (>90%). Recommend closing background applications.")
    elif ram_percent >= 75.0:
        memory_pressure = "warning"
        advisories.append("Host RAM usage elevated (>75%).")

    # Check VRAM pressure (if CUDA available)
    if cuda_available:
        vram_pct = gpu_info.get("vram_percent", 0.0)
        if vram_pct >= 90.0:
            memory_pressure = "critical"
            advisories.append("GPU VRAM nearly exhausted (>90%). Purge CUDA cache or reduce batch size.")
        elif vram_pct >= 80.0 and memory_pressure != "critical":
            memory_pressure = "warning"
            advisories.append("GPU VRAM usage elevated (>80%).")

        temp = gpu_info.get("temperature_c")
        if temp and temp >= 85.0:
            throttle_detected = True
            advisories.append(f"GPU thermal threshold reached ({temp} C). Hardware thermal throttling may occur.")

    if not advisories:
        advisories.append("All compute resources operating within optimal parameters.")

    return {
        "timestamp": now,
        "cpu": {
            "percent": cpu_percent,
            "logical_cores": logical_cores,
            "per_core_percent": per_core_percent
        },
        "ram": {
            "total_mb": ram_total_mb,
            "used_mb": ram_used_mb,
            "available_mb": ram_available_mb,
            "percent": ram_percent
        },
        "process": {
            "rss_mb": process_ram_mb,
            "active_threads": active_threads
        },
        "gpu": gpu_info,
        "health": {
            "memory_pressure": memory_pressure,
            "throttle_detected": throttle_detected,
            "status": "healthy" if memory_pressure == "normal" and not throttle_detected else ("warning" if memory_pressure == "warning" else "critical"),
            "advisories": advisories
        }
    }


def purge_system_memory() -> Dict[str, Any]:
    """
    Execute garbage collection and release cached PyTorch CUDA tensors back to OS.
    Returns memory reclaimed statistics.
    """
    # Baseline before
    before_ram_mb = 0.0
    if _HAS_PSUTIL:
        try:
            before_ram_mb = round(psutil.Process(os.getpid()).memory_info().rss / (1024 * 1024), 1)
        except Exception:
            pass

    before_vram_res_mb = 0.0
    if _HAS_TORCH and torch.cuda.is_available():
        try:
            before_vram_res_mb = round(torch.cuda.memory_reserved(0) / (1024 * 1024), 1)
        except Exception:
            pass

    # Execute purge
    gc.collect()
    cuda_purged = False
    if _HAS_TORCH and torch.cuda.is_available():
        try:
            torch.cuda.empty_cache()
            torch.cuda.ipc_collect()
            cuda_purged = True
        except Exception:
            pass

    # Post-purge measurements
    after_ram_mb = before_ram_mb
    if _HAS_PSUTIL:
        try:
            after_ram_mb = round(psutil.Process(os.getpid()).memory_info().rss / (1024 * 1024), 1)
        except Exception:
            pass

    after_vram_res_mb = before_vram_res_mb
    if _HAS_TORCH and torch.cuda.is_available():
        try:
            after_vram_res_mb = round(torch.cuda.memory_reserved(0) / (1024 * 1024), 1)
        except Exception:
            pass

    vram_freed_mb = max(0.0, round(before_vram_res_mb - after_vram_res_mb, 1))
    ram_freed_mb = max(0.0, round(before_ram_mb - after_ram_mb, 1))

    return {
        "status": "success",
        "cuda_purged": cuda_purged,
        "vram_freed_mb": vram_freed_mb,
        "ram_freed_mb": ram_freed_mb,
        "current_vram_reserved_mb": after_vram_res_mb,
        "current_process_ram_mb": after_ram_mb,
        "message": f"Successfully purged cache. Reclaimed {vram_freed_mb} MB VRAM and {ram_freed_mb} MB RAM."
    }

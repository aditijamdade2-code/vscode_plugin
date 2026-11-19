import os
import psutil
import platform
import torch
from typing import Dict, Any

def get_compute_info() -> Dict[str, Any]:
    """
    Returns compute specifications (GPU or CPU) and system status.
    """
    cpu_count = os.cpu_count() or 4
    try:
        mem = psutil.virtual_memory()
        total_ram_gb = round(mem.total / (1024 ** 3), 1)
        avail_ram_gb = round(mem.available / (1024 ** 3), 1)
    except Exception:
        total_ram_gb = 16.0
        avail_ram_gb = 8.0

    cuda_avail = False
    gpu_name = None
    vram_gb = None
    try:
        cuda_avail = torch.cuda.is_available()
        if cuda_avail:
            gpu_name = torch.cuda.get_device_name(0)
            vram_gb = round(torch.cuda.get_device_properties(0).total_memory / (1024 ** 3), 1)
    except Exception:
        pass

    if cuda_avail:
        device_id = "cuda:0"
        name = f"NVIDIA GPU ({gpu_name} • {vram_gb} GB VRAM)"
        mode = "CUDA GPU Mode • High-Speed Acceleration"
    else:
        device_id = "cpu"
        name = f"CPU ({platform.processor() or 'Host Processor'})"
        mode = "CPU Mode"

    return {
        "device": device_id,
        "name": name,
        "cpu_cores": cpu_count,
        "total_ram_gb": total_ram_gb,
        "available_ram_gb": avail_ram_gb,
        "cuda_available": cuda_avail,
        "gpu_name": gpu_name,
        "vram_gb": vram_gb,
        "torch_version": torch.__version__,
        "mode": mode
    }

# Backward compatibility alias
def get_compute_device_info():
    info = get_compute_info()
    devices = []
    if info.get("cuda_available"):
        for i in range(torch.cuda.device_count()):
            props = torch.cuda.get_device_properties(i)
            devices.append({
                "index": i,
                "id": f"cuda:{i}",
                "name": props.name,
                "total_memory_gb": round(props.total_memory / (1024 ** 3), 2),
                "type": "NVIDIA GPU"
            })
        active_dev = "cuda:0"
        rec_batch = 16
    else:
        devices.append({
            "index": 0,
            "id": "cpu",
            "name": info["name"],
            "total_memory_gb": info["total_ram_gb"],
            "type": "CPU"
        })
        active_dev = "cpu"
        rec_batch = 4

    return {
        "cuda_available": info.get("cuda_available", False),
        "device_count": len(devices) if info.get("cuda_available") else 0,
        "active_device": active_dev,
        "recommended_batch_size": rec_batch,
        "devices": devices,
        "torch_version": info["torch_version"],
        "mode": info["mode"],
        "cpu_cores": info["cpu_cores"],
        "ram_gb": info["total_ram_gb"]
    }

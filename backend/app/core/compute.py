import os
import psutil
import platform
import torch
from typing import Dict, Any

def get_compute_info() -> Dict[str, Any]:
    """
    Returns CPU compute specifications and system status.
    """
    cpu_count = os.cpu_count() or 4
    try:
        mem = psutil.virtual_memory()
        total_ram_gb = round(mem.total / (1024 ** 3), 1)
        avail_ram_gb = round(mem.available / (1024 ** 3), 1)
    except Exception:
        total_ram_gb = 16.0
        avail_ram_gb = 8.0

    return {
        "device": "cpu",
        "name": f"CPU ({platform.processor() or 'Host Processor'})",
        "cpu_cores": cpu_count,
        "total_ram_gb": total_ram_gb,
        "available_ram_gb": avail_ram_gb,
        "torch_version": torch.__version__,
        "mode": "CPU Mode"
    }

# Backward compatibility alias
def get_compute_device_info():
    info = get_compute_info()
    return {
        "cuda_available": False,
        "device_count": 0,
        "active_device": "cpu",
        "recommended_batch_size": 4,
        "devices": [{
            "index": 0,
            "id": "cpu",
            "name": info["name"],
            "total_memory_gb": info["total_ram_gb"],
            "type": "CPU"
        }],
        "torch_version": info["torch_version"],
        "mode": "CPU Mode",
        "cpu_cores": info["cpu_cores"],
        "ram_gb": info["total_ram_gb"]
    }

"""
=============================================================================
Lyra AI Platform — Neural Speech-to-Text & Multimodal Audio Engine
High-throughput offline audio transcription and multi-lingual translation
powered by OpenAI Whisper (tiny / base models) with zero cloud dependencies.
=============================================================================
"""

import os
import sys
import time
import math
import tempfile
import traceback
from pathlib import Path
from typing import Optional, Dict, Any, List

# Suppress Windows modal error dialogs
if os.name == "nt":
    try:
        import ctypes
        ctypes.windll.kernel32.SetErrorMode(0x0001 | 0x0002 | 0x8000)
    except Exception:
        pass

import torch

# Base paths
_BACKEND_DIR = os.path.dirname(os.path.abspath(__file__))
_MODELS_WHISPER_DIR = os.path.join(_BACKEND_DIR, "models_whisper")
os.makedirs(_MODELS_WHISPER_DIR, exist_ok=True)

# Global model cache to avoid re-loading weights on each request
_LOADED_MODELS: Dict[str, Any] = {}


def get_optimal_device(requested_device: Optional[str] = None) -> str:
    """Auto-detect optimal compute device (NVIDIA CUDA GPU, Apple MPS, or multi-core CPU)."""
    try:
        if requested_device:
            req = str(requested_device).strip().lower()
            if req in ["cuda", "gpu", "cuda:0"]:
                if torch.cuda.is_available():
                    return "cuda:0"
            elif req == "mps":
                if hasattr(torch.backends, "mps") and torch.backends.mps.is_available():
                    return "mps"
            elif req == "cpu":
                return "cpu"
        
        # Default auto-detection
        if torch.cuda.is_available():
            return "cuda:0"
        elif hasattr(torch.backends, "mps") and torch.backends.mps.is_available():
            return "mps"
        return "cpu"
    except Exception:
        return "cpu"


def get_device_friendly_name(device_str: str) -> str:
    """Return a human-friendly description of the hardware accelerator."""
    try:
        if device_str.startswith("cuda") and torch.cuda.is_available():
            dev_name = torch.cuda.get_device_name(0)
            return f"NVIDIA GPU ({dev_name})"
        elif device_str == "mps":
            return "Apple Silicon Neural Engine (MPS)"
        else:
            cpu_cores = os.cpu_count() or 4
            return f"CPU Multi-Threading ({cpu_cores} Cores)"
    except Exception:
        return "Standard CPU"


def get_available_whisper_models() -> List[Dict[str, Any]]:
    """Scan local models_whisper directory and return available models."""
    models = []
    
    known_specs = {
        "tiny": {
            "name": "Whisper Tiny",
            "file": "tiny.pt",
            "params": "39 Million",
            "vram": "~1 GB",
            "relative_speed": "~32x realtime (CPU)",
            "description": "Ultra-fast lightweight speech transcription with lowest memory footprint."
        },
        "base": {
            "name": "Whisper Base",
            "file": "base.pt",
            "params": "74 Million",
            "vram": "~1 GB",
            "relative_speed": "~16x realtime (CPU)",
            "description": "Balanced high-accuracy speech transcription across diverse accents and noisy audio."
        }
    }
    
    for key, spec in known_specs.items():
        weight_path = os.path.join(_MODELS_WHISPER_DIR, spec["file"])
        exists = os.path.exists(weight_path)
        file_size_mb = round(os.path.getsize(weight_path) / (1024 * 1024), 1) if exists else 0.0
        
        models.append({
            "id": key,
            "label": f"{spec['name']} ({spec['params']})",
            "name": spec["name"],
            "filename": spec["file"],
            "parameters": spec["params"],
            "vram_requirement": spec["vram"],
            "relative_speed": spec["relative_speed"],
            "description": spec["description"],
            "installed": exists,
            "size_mb": file_size_mb,
            "local_path": weight_path if exists else None
        })
    
    return models


def load_whisper_model(model_size: str = "tiny", device: Optional[str] = None):
    """Load and cache Whisper model on specified device."""
    import whisper
    
    model_size = (model_size or "tiny").lower().strip()
    active_device = get_optimal_device(device)
    cache_key = f"{model_size}_{active_device}"
    
    if cache_key in _LOADED_MODELS:
        return _LOADED_MODELS[cache_key], active_device
    
    # Load model from local download root
    model = whisper.load_model(
        name=model_size,
        download_root=_MODELS_WHISPER_DIR,
        device=active_device
    )
    _LOADED_MODELS[cache_key] = model
    return model, active_device


def format_timestamp(seconds: float, srt: bool = True) -> str:
    """Format seconds into HH:MM:SS,mmm (SRT) or HH:MM:SS.mmm (VTT)."""
    assert seconds >= 0, "non-negative timestamp expected"
    milliseconds = round(seconds * 1000.0)

    hours = milliseconds // 3_600_000
    milliseconds -= hours * 3_600_000

    minutes = milliseconds // 60_000
    milliseconds -= minutes * 60_000

    secs = milliseconds // 1_000
    milliseconds -= secs * 1_000

    separator = "," if srt else "."
    return f"{hours:02d}:{minutes:02d}:{secs:02d}{separator}{milliseconds:03d}"


def generate_srt(segments: List[Dict[str, Any]]) -> str:
    """Generate SubRip Subtitle (.srt) format from transcription segments."""
    output = []
    for i, seg in enumerate(segments, start=1):
        start_ts = format_timestamp(seg.get("start", 0.0), srt=True)
        end_ts = format_timestamp(seg.get("end", 0.0), srt=True)
        text = seg.get("text", "").strip()
        output.append(f"{i}\n{start_ts} --> {end_ts}\n{text}\n")
    return "\n".join(output).strip()


def generate_vtt(segments: List[Dict[str, Any]]) -> str:
    """Generate WebVTT (.vtt) format from transcription segments."""
    output = ["WEBVTT\n"]
    for seg in segments:
        start_ts = format_timestamp(seg.get("start", 0.0), srt=False)
        end_ts = format_timestamp(seg.get("end", 0.0), srt=False)
        text = seg.get("text", "").strip()
        output.append(f"{start_ts} --> {end_ts}\n{text}\n")
    return "\n".join(output).strip()


def transcribe_audio(
    audio_path: str,
    model_size: str = "tiny",
    task: str = "transcribe",
    language: Optional[str] = None,
    device: Optional[str] = None,
    temperature: float = 0.0,
    timestamps: bool = True
) -> Dict[str, Any]:
    """
    Transcribe or translate an audio file using local Whisper.
    
    Args:
        audio_path: Absolute or relative path to the audio file.
        model_size: 'tiny' or 'base'.
        task: 'transcribe' (original language) or 'translate' (translate to English).
        language: ISO-639-1 language code (e.g., 'en', 'es', 'fr', 'de') or None for auto-detection.
        device: 'cpu', 'cuda:0', 'mps', or None (auto-detect).
        temperature: Sampling temperature (0.0 = greedy deterministic).
        timestamps: Whether to extract timestamped sentence/phrase segments.
        
    Returns:
        Structured dictionary containing text, segments, srt, vtt, language, latency, device info.
    """
    if not os.path.exists(audio_path):
        raise FileNotFoundError(f"Audio file not found: {audio_path}")
    
    start_time = time.time()
    model, active_device = load_whisper_model(model_size=model_size, device=device)
    device_name = get_device_friendly_name(active_device)
    
    # FP16 is only supported and beneficial on CUDA GPUs
    use_fp16 = active_device.startswith("cuda")
    
    options: Dict[str, Any] = {
        "task": task if task in ["transcribe", "translate"] else "transcribe",
        "fp16": use_fp16,
        "temperature": float(temperature)
    }
    
    if language and str(language).strip().lower() not in ["", "auto", "none"]:
        options["language"] = str(language).strip().lower()
    
    # Run Whisper inference
    result = model.transcribe(audio_path, **options)
    
    latency_ms = round((time.time() - start_time) * 1000, 1)
    
    raw_segments = result.get("segments", [])
    formatted_segments = []
    
    total_duration = 0.0
    for idx, seg in enumerate(raw_segments):
        start_sec = round(seg.get("start", 0.0), 2)
        end_sec = round(seg.get("end", 0.0), 2)
        if end_sec > total_duration:
            total_duration = end_sec
            
        formatted_segments.append({
            "id": idx + 1,
            "start": start_sec,
            "end": end_sec,
            "start_formatted": format_timestamp(start_sec, srt=False),
            "end_formatted": format_timestamp(end_sec, srt=False),
            "text": seg.get("text", "").strip(),
            "avg_logprob": round(seg.get("avg_logprob", 0.0), 3),
            "no_speech_prob": round(seg.get("no_speech_prob", 0.0), 3)
        })
    
    # Generate Subtitle files
    srt_content = generate_srt(formatted_segments)
    vtt_content = generate_vtt(formatted_segments)
    
    full_text = result.get("text", "").strip()
    detected_lang = result.get("language", "en")
    
    return {
        "success": True,
        "text": full_text,
        "task": options["task"],
        "language": detected_lang,
        "duration_seconds": round(total_duration, 2),
        "segments": formatted_segments,
        "segment_count": len(formatted_segments),
        "srt": srt_content,
        "vtt": vtt_content,
        "device": active_device,
        "device_info": device_name,
        "model": model_size,
        "latency_ms": latency_ms,
        "word_count": len(full_text.split()),
        "audio_file": os.path.basename(audio_path)
    }

"""
=============================================================================
Lyra AI Platform — Neural LLM Reasoning & Local Code Intelligence Engine
Powered by TinyLlama-1.1B-Chat (1.1B) and GPT-2 (124M) with 100% offline weights,
hardware accelerator auto-detection (CPU / CUDA / MPS), and LoRA adapter support.
=============================================================================
"""

import os
import sys
import time
import threading
from pathlib import Path
from typing import Optional, Dict, Any, List

# Suppress Windows modal error dialogs
if os.name == "nt":
    try:
        import ctypes
        ctypes.windll.kernel32.SetErrorMode(0x0001 | 0x0002 | 0x8000)
    except Exception:
        pass

# Prevent transformers from probing incompatible tensorflow or remote hubs
sys.modules["tensorflow"] = None
os.environ["USE_TF"] = "0"
os.environ["USE_TORCH"] = "1"
os.environ["HF_HUB_OFFLINE"] = "1"
os.environ["TRANSFORMERS_OFFLINE"] = "1"

import torch

# Base directories
_BACKEND_DIR = os.path.dirname(os.path.abspath(__file__))
_MODELS_LLM_DIR = os.path.join(_BACKEND_DIR, "models_llm")
_GPT2_DIR = os.path.join(_MODELS_LLM_DIR, "gpt2")
_TINYLLAMA_DIR = os.path.join(_MODELS_LLM_DIR, "tinyllama")
_LORA_DIR = os.path.join(_BACKEND_DIR, "data", "lora_adapters")

os.makedirs(_MODELS_LLM_DIR, exist_ok=True)
os.makedirs(_LORA_DIR, exist_ok=True)

# Thread-safe model cache
_LOADED_LLMS: Dict[str, Any] = {}
_MODEL_LOCK = threading.Lock()

# LoRA Support via PEFT
_HAS_PEFT = False
try:
    import peft
    _HAS_PEFT = True
except Exception:
    _HAS_PEFT = False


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


def get_available_llm_models() -> List[Dict[str, Any]]:
    """Scan local models_llm directory and return metadata for available models."""
    models = []
    
    specs = {
        "tinyllama": {
            "id": "tinyllama",
            "name": "TinyLlama 1.1B Chat",
            "directory": _TINYLLAMA_DIR,
            "params": "1.1 Billion",
            "architecture": "Llama-2 Transformer (32 Layers, 16 Attention Heads)",
            "speed": "~15-25 tok/s (CPU)",
            "vram_requirement": "~2.2 GB FP16",
            "description": "Instruction-tuned edge LLM for multi-turn chat, code reasoning, and YOLO/Vision pipeline advice.",
            "supports_chat": True,
            "supports_lora": True
        },
        "gpt2": {
            "id": "gpt2",
            "name": "GPT-2 Fast",
            "directory": _GPT2_DIR,
            "params": "124 Million",
            "architecture": "Decoder Transformer (12 Layers, 12 Attention Heads)",
            "speed": "~40-60 tok/s (CPU)",
            "vram_requirement": "~500 MB",
            "description": "Ultra-lightweight text generator with near-zero latency for fast completions and low-memory hosts.",
            "supports_chat": False,
            "supports_lora": False
        }
    }
    
    for key, spec in specs.items():
        dir_path = spec["directory"]
        installed = False
        size_mb = 0.0
        
        if os.path.exists(dir_path):
            files = [os.path.join(dir_path, f) for f in os.listdir(dir_path) if os.path.isfile(os.path.join(dir_path, f))]
            total_bytes = sum(os.path.getsize(f) for f in files)
            if total_bytes > 10 * 1024 * 1024:  # > 10MB
                installed = True
                size_mb = round(total_bytes / (1024 * 1024), 1)
                
        models.append({
            "id": spec["id"],
            "name": spec["name"],
            "parameters": spec["params"],
            "architecture": spec["architecture"],
            "relative_speed": spec["speed"],
            "vram_requirement": spec["vram_requirement"],
            "description": spec["description"],
            "supports_chat": spec["supports_chat"],
            "supports_lora": spec["supports_lora"],
            "installed": installed,
            "size_mb": size_mb,
            "local_path": dir_path if installed else None
        })
        
    return models


def load_llm_model(model_name: str = "tinyllama", device: Optional[str] = None):
    """
    Load tokenizer and causal language model into memory with hardware acceleration.
    Cached per (model_name, device).
    """
    from transformers import AutoModelForCausalLM, AutoTokenizer
    
    model_name = (model_name or "tinyllama").lower().strip()
    active_device = get_optimal_device(device)
    cache_key = f"{model_name}_{active_device}"
    
    with _MODEL_LOCK:
        if cache_key in _LOADED_LLMS:
            return _LOADED_LLMS[cache_key]["model"], _LOADED_LLMS[cache_key]["tokenizer"], active_device
        
        target_dir = _TINYLLAMA_DIR if model_name == "tinyllama" else _GPT2_DIR
        if not os.path.exists(target_dir):
            # Fallback to whatever directory is available
            if os.path.exists(_GPT2_DIR):
                target_dir = _GPT2_DIR
                model_name = "gpt2"
            elif os.path.exists(_TINYLLAMA_DIR):
                target_dir = _TINYLLAMA_DIR
                model_name = "tinyllama"
            else:
                raise FileNotFoundError(f"LLM weights directory not found for: {model_name}")

        tokenizer = AutoTokenizer.from_pretrained(target_dir, local_files_only=True)
        if tokenizer.pad_token is None:
            tokenizer.pad_token = tokenizer.eos_token
            
        model_dtype = torch.float16 if active_device.startswith("cuda") else torch.float32
        
        model = AutoModelForCausalLM.from_pretrained(
            target_dir,
            torch_dtype=model_dtype,
            local_files_only=True
        )
        
        if active_device != "cpu":
            model = model.to(active_device)
            
        model.eval()
        
        _LOADED_LLMS[cache_key] = {
            "model": model,
            "tokenizer": tokenizer,
            "device": active_device,
            "model_name": model_name
        }
        
        return model, tokenizer, active_device


def apply_lora_adapter_if_exists(model, adapter_name_or_path: str):
    """Optionally attach PEFT LoRA fine-tuned weights to base model."""
    if not _HAS_PEFT:
        return model
        
    candidate_paths = [
        adapter_name_or_path,
        os.path.join(_LORA_DIR, adapter_name_or_path),
        os.path.join(_LORA_DIR, "default")
    ]
    
    for path in candidate_paths:
        if path and os.path.exists(os.path.join(path, "adapter_config.json")):
            try:
                from peft import PeftModel
                peft_model = PeftModel.from_pretrained(model, path)
                peft_model.eval()
                return peft_model
            except Exception as e:
                print(f"[Lyra LLM] Warning: Failed to load LoRA adapter from {path}: {e}")
                
    return model


DEFAULT_SYSTEM_PROMPT = (
    "You are Lyra, an expert AI software and machine learning assistant for the Lyra AI Platform. "
    "You have deep knowledge of Computer Vision (YOLOv8 Object Detection, Segmentation, Pose, OBB, and YOLO-World), "
    "Document Table OCR, Speech-to-Text transcription with Whisper, and Edge AI deployment. "
    "Answer technical queries concisely, accurately, and professionally. Use GitHub-flavored Markdown for code snippets."
)


def generate_chat_response(
    messages: List[Dict[str, str]],
    model_name: str = "tinyllama",
    max_new_tokens: int = 220,
    temperature: float = 0.7,
    top_p: float = 0.9,
    device: Optional[str] = None,
    lora_adapter: Optional[str] = None
) -> Dict[str, Any]:
    """
    Generate an assistant response for multi-turn chat messages.
    """
    start_time = time.time()
    model, tokenizer, active_device = load_llm_model(model_name=model_name, device=device)
    
    if lora_adapter:
        model = apply_lora_adapter_if_exists(model, lora_adapter)
        
    device_name = get_device_friendly_name(active_device)
    
    # 1. Format prompt
    if model_name == "tinyllama" and hasattr(tokenizer, "apply_chat_template"):
        # Format with system message if missing
        has_system = any(m.get("role") == "system" for m in messages)
        formatted_messages = list(messages)
        if not has_system:
            formatted_messages.insert(0, {"role": "system", "content": DEFAULT_SYSTEM_PROMPT})
            
        prompt = tokenizer.apply_chat_template(
            formatted_messages,
            tokenize=False,
            add_generation_prompt=True
        )
    else:
        # GPT-2 or fallback prompt formatting
        prompt_parts = []
        for m in messages:
            role = m.get("role", "user").capitalize()
            content = m.get("content", "").strip()
            prompt_parts.append(f"{role}: {content}")
        prompt_parts.append("Assistant:")
        prompt = "\n\n".join(prompt_parts)

    inputs = tokenizer(prompt, return_tensors="pt")
    input_length = inputs.input_ids.shape[1]
    
    if active_device != "cpu":
        inputs = {k: v.to(active_device) for k, v in inputs.items()}
        
    # Generation parameters
    gen_kwargs = {
        "max_new_tokens": int(max_new_tokens),
        "pad_token_id": tokenizer.pad_token_id or tokenizer.eos_token_id,
        "eos_token_id": tokenizer.eos_token_id,
        "do_sample": temperature > 0.0,
    }
    if temperature > 0.0:
        gen_kwargs["temperature"] = float(temperature)
        gen_kwargs["top_p"] = float(top_p)
        
    with torch.no_grad():
        output_tokens = model.generate(**inputs, **gen_kwargs)
        
    latency_ms = round((time.time() - start_time) * 1000, 1)
    
    # Extract only newly generated tokens
    new_tokens = output_tokens[0][input_length:]
    generated_text = tokenizer.decode(new_tokens, skip_special_tokens=True).strip()
    
    # Clean up trailing assistant/user artifacts if any
    for stop_seq in ["<|user|>", "</s>", "User:", "\nUser"]:
        if stop_seq in generated_text:
            generated_text = generated_text.split(stop_seq)[0].strip()

    tokens_generated = len(new_tokens)
    tok_per_sec = round((tokens_generated / max(0.001, (latency_ms / 1000.0))), 1)

    return {
        "success": True,
        "reply": generated_text,
        "model": model_name,
        "device": active_device,
        "device_info": device_name,
        "tokens_generated": tokens_generated,
        "tokens_per_second": tok_per_sec,
        "latency_ms": latency_ms
    }


def explain_code_snippet(
    code: str,
    language: str = "python",
    model_name: str = "tinyllama",
    device: Optional[str] = None
) -> Dict[str, Any]:
    """
    Explain a code snippet selected in the VS Code editor.
    """
    user_query = (
        f"Please review and explain the following {language} code snippet. "
        "Highlight what it does, key functions, potential edge cases, and performance considerations:\n\n"
        f"```{language}\n{code}\n```"
    )
    
    messages = [
        {"role": "system", "content": "You are Lyra, a senior developer and code reviewer. Provide structured, insightful code explanations in Markdown."},
        {"role": "user", "content": user_query}
    ]
    
    return generate_chat_response(
        messages=messages,
        model_name=model_name,
        max_new_tokens=300,
        temperature=0.4,
        device=device
    )

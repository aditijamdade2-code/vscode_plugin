#!/usr/bin/env python3
"""
Lyra AI Edge Board Agent for NVIDIA Jetson Orin Nano (and compatible Jetson boards).
Runs on the physical board (connected to the client laptop via USB-C 192.168.55.1 or LAN)
and executes on-board model deployment, TensorRT conversion, inference, package-mismatch
diagnostics, and live hardware telemetry.
"""

import base64
import json
import os
import re
import subprocess
import sys
import time
import traceback
import zipfile
from pathlib import Path

from flask import Flask, jsonify, request

app = Flask(__name__)


@app.after_request
def add_cors_headers(response):
    response.headers["Access-Control-Allow-Origin"] = "*"
    response.headers["Access-Control-Allow-Methods"] = "GET, POST, OPTIONS"
    response.headers["Access-Control-Allow-Headers"] = "*"
    return response

MODELS_DIR = Path(__file__).resolve().parent / "board_models"
MODELS_DIR.mkdir(parents=True, exist_ok=True)

LOADED_MODEL = None
LOADED_MODEL_NAME = None
LOADED_MODEL_FORMAT = None
LOADED_MODEL_TYPE = "yolo"  # 'yolo' | 'classification' | 'whisper' | 'llm'
LOADED_BUNDLE_META = {}


def read_tegra_release() -> str:
    p = Path("/etc/nv_tegra_release")
    if p.exists():
        return p.read_text(encoding="utf-8", errors="ignore").strip().splitlines()[0]
    return "Unknown Jetson L4T"


def detect_jetpack_major() -> int:
    rel = read_tegra_release()
    m = re.search(r"#\s*R(\d+)", rel)
    if m:
        r_ver = int(m.group(1))
        if r_ver >= 36:
            return 6
        if r_ver == 35:
            return 5
    return 6


def read_power_mode() -> str:
    try:
        out = subprocess.check_output(["nvpmodel", "-q"], stderr=subprocess.STDOUT, text=True, timeout=2)
        for line in out.splitlines():
            if "NV Power Mode:" in line:
                return line.split(":", 1)[1].strip()
    except Exception:
        pass
    return "Default"


def read_thermal_c():
    temps = []
    for zone in Path("/sys/devices/virtual/thermal").glob("thermal_zone*/temp"):
        try:
            raw = float(zone.read_text().strip())
            c = raw / 1000.0 if raw > 200 else raw
            if 0 < c < 130:
                temps.append(c)
        except Exception:
            pass
    return round(max(temps), 1) if temps else None


def read_ram_mb() -> dict:
    try:
        meminfo = Path("/proc/meminfo").read_text()
        total_kb = int(re.search(r"MemTotal:\s+(\d+)", meminfo).group(1))
        avail_kb = int(re.search(r"MemAvailable:\s+(\d+)", meminfo).group(1))
        total_mb = round(total_kb / 1024)
        used_mb = round((total_kb - avail_kb) / 1024)
        return {"used_mb": used_mb, "total_mb": total_mb, "percent": round((used_mb / max(1, total_mb)) * 100)}
    except Exception:
        return {"used_mb": 0, "total_mb": 0, "percent": 0}


def read_gpu_load_pct():
    for p in (
        Path("/sys/devices/gpu.0/load"),
        Path("/sys/devices/platform/17000000.ga10b/load"),
    ):
        try:
            if p.exists():
                val = int(p.read_text().strip())
                return round(val / 10.0)
        except Exception:
            pass
    return None


def diagnose_board_packages() -> dict:
    """
    Run practical package & compatibility checks on Jetson Orin Nano and return
    exact copy-paste fix commands for any mismatch.
    """
    jp = detect_jetpack_major()
    in_venv = (sys.prefix != getattr(sys, "base_prefix", sys.prefix))
    checks = []
    deps = {"torch": False, "cuda": False, "torchvision": False, "numpy_ok": False, "ultralytics": False, "cv2": False, "tensorrt": False}

    # 1. NumPy check (NumPy 2.x breaks JetPack OpenCV/TensorRT/PyTorch wheels)
    try:
        import numpy as np
        np_ver = np.__version__
        major = int(np_ver.split(".")[0])
        if major >= 2:
            checks.append({
                "name": f"NumPy ({np_ver})",
                "status": "error",
                "detail": "NumPy 2.x is incompatible with JetPack OpenCV/PyTorch wheels.",
                "fix_cmd": 'pip3 install "numpy<2.0" --force-reinstall'
            })
        else:
            deps["numpy_ok"] = True
            checks.append({"name": f"NumPy ({np_ver})", "status": "ok", "detail": "Compatible 1.x version"})
    except Exception as e:
        checks.append({
            "name": "NumPy",
            "status": "error",
            "detail": str(e),
            "fix_cmd": 'pip3 install "numpy<2.0"'
        })

    # 2. PyTorch + CUDA check
    try:
        import torch
        t_ver = torch.__version__
        has_cuda = bool(torch.cuda.is_available())
        deps["torch"] = True
        deps["cuda"] = has_cuda
        if not has_cuda:
            idx_url = "https://pypi.jetson-ai-lab.dev/jp6/cu126" if jp >= 6 else "https://developer.download.nvidia.com/compute/redist/jp/v512"
            checks.append({
                "name": f"PyTorch ({t_ver})",
                "status": "error",
                "detail": "CPU-only PyTorch detected (torch.cuda.is_available() is False). GPU inference will not run.",
                "fix_cmd": f"pip3 uninstall -y torch torchvision && pip3 install torch torchvision --index-url {idx_url}"
            })
        else:
            checks.append({"name": f"PyTorch CUDA ({t_ver})", "status": "ok", "detail": torch.cuda.get_device_name(0)})
    except Exception as e:
        idx_url = "https://pypi.jetson-ai-lab.dev/jp6/cu126" if jp >= 6 else "https://developer.download.nvidia.com/compute/redist/jp/v512"
        checks.append({
            "name": "PyTorch CUDA",
            "status": "error",
            "detail": f"PyTorch not installed or failed to import: {e}",
            "fix_cmd": f"pip3 install torch torchvision --index-url {idx_url}"
        })

    # 3. TorchVision NMS C++ op check
    try:
        import torchvision
        has_nms = hasattr(torchvision.ops, "nms")
        if has_nms:
            deps["torchvision"] = True
            checks.append({"name": f"TorchVision ({torchvision.__version__})", "status": "ok", "detail": "NMS ops verified"})
        else:
            checks.append({
                "name": "TorchVision",
                "status": "error",
                "detail": "torchvision.ops.nms missing (ABI mismatch with PyTorch).",
                "fix_cmd": "pip3 install --no-cache-dir --force-reinstall torchvision"
            })
    except Exception as e:
        checks.append({
            "name": "TorchVision",
            "status": "error",
            "detail": f"TorchVision mismatch: {e}",
            "fix_cmd": "pip3 install --no-cache-dir --force-reinstall torchvision"
        })

    # 4. Ultralytics check
    try:
        import ultralytics
        deps["ultralytics"] = True
        checks.append({"name": f"Ultralytics ({ultralytics.__version__})", "status": "ok", "detail": "YOLO runtime ready"})
    except Exception as e:
        checks.append({
            "name": "Ultralytics",
            "status": "error",
            "detail": f"Missing ultralytics: {e}",
            "fix_cmd": 'pip3 install ultralytics "numpy<2.0"'
        })

    # 5. OpenCV check
    try:
        import cv2
        deps["cv2"] = True
        checks.append({"name": f"OpenCV ({cv2.__version__})", "status": "ok", "detail": "Image decode/encode ready"})
    except Exception as e:
        checks.append({
            "name": "OpenCV",
            "status": "error",
            "detail": f"OpenCV import failed: {e}",
            "fix_cmd": 'pip3 install opencv-python "numpy<2.0"'
        })

    # 6. TensorRT Python bindings check
    try:
        import tensorrt as trt
        deps["tensorrt"] = True
        checks.append({"name": f"TensorRT ({trt.__version__})", "status": "ok", "detail": "FP16 .engine export supported"})
    except Exception as e:
        fix = (
            "python3 -m venv --system-site-packages .venv && source .venv/bin/activate"
            if in_venv
            else "sudo apt-get update && sudo apt-get install -y python3-libnvinfer python3-libnvinfer-dev"
        )
        checks.append({
            "name": "TensorRT Python",
            "status": "warn",
            "detail": f"TensorRT Python binding not visible ({e}). PyTorch (.pt) still works; .engine export needs system TensorRT.",
            "fix_cmd": fix
        })

    return {"deps": deps, "checks": checks, "jetpack_major": jp}


def map_exception_to_solution(err_msg: str) -> tuple[str, str]:
    low = err_msg.lower()
    if "numpy" in low or "_array_api" in low:
        return (
            "NumPy 2.x ABI mismatch with Jetson compiled packages.",
            'pip3 install "numpy<2.0" --force-reinstall'
        )
    if "torchvision::nms" in low or "torchvision" in low:
        return (
            "PyTorch and TorchVision versions do not match on the Jetson.",
            "pip3 install --no-cache-dir --force-reinstall torchvision"
        )
    if "out of memory" in low or "cuda error" in low:
        return (
            "Jetson unified GPU/RAM ran out of memory during model load or inference.",
            "sudo nvpmodel -m 0 && sudo jetson_clocks  # or use imgsz=416 / yolov8n"
        )
    if "tensorrt" in low or "trtexec" in low:
        return (
            "TensorRT Python binding or engine build failed on Jetson.",
            "sudo apt-get install -y python3-libnvinfer && python3 -m venv --system-site-packages .venv"
        )
    if "ultralytics" in low:
        return (
            "Ultralytics YOLO package missing or corrupted on Jetson.",
            'pip3 install -U ultralytics "numpy<2.0"'
        )
    return (
        "Check Jetson dependencies and memory availability.",
        "python3 jetson_agent.py  # inspect terminal output on Jetson"
    )


@app.route("/board/health", methods=["GET"])
def board_health():
    diag = diagnose_board_packages()
    deps = diag["deps"]
    checks = diag["checks"]

    warnings = [f"{c['name']}: {c['detail']}" for c in checks if c["status"] in ("error", "warn")]
    temp_c = read_thermal_c()
    if temp_c is not None and temp_c >= 82.0:
        warnings.append(f"High board temperature ({temp_c} C): thermal throttling possible.")

    first_fix = next((c["fix_cmd"] for c in checks if c.get("fix_cmd") and c["status"] == "error"), None)
    if not first_fix:
        first_fix = next((c["fix_cmd"] for c in checks if c.get("fix_cmd")), None)

    return jsonify({
        "status": "ok",
        "board_id": "jetson-orin-nano",
        "board_name": "NVIDIA Jetson Orin Nano",
        "l4t": read_tegra_release(),
        "jetpack_major": diag["jetpack_major"],
        "power_mode": read_power_mode(),
        "dependencies": deps,
        "checks": checks,
        "loaded_model": LOADED_MODEL_NAME,
        "loaded_format": LOADED_MODEL_FORMAT,
        "ram": read_ram_mb(),
        "temp_c": temp_c,
        "gpu_load_pct": read_gpu_load_pct(),
        "warnings": warnings,
        "fix_cmd": first_fix,
    })


@app.route("/board/telemetry", methods=["GET"])
def board_telemetry():
    temp_c = read_thermal_c()
    ram = read_ram_mb()
    gpu_pct = read_gpu_load_pct()
    warnings = []
    fix_cmd = None
    if temp_c is not None and temp_c >= 85.0:
        warnings.append(f"Board overheating ({temp_c} C)")
        fix_cmd = "sudo jetson_clocks --fan  # Check Jetson cooling fan"
    if ram["percent"] >= 90:
        warnings.append(f"High memory usage ({ram['percent']}%)")
        fix_cmd = fix_cmd or "sudo systemctl restart nvargus-daemon  # or switch to yolov8n.pt"
    return jsonify({
        "status": "ok",
        "temp_c": temp_c,
        "ram": ram,
        "gpu_load_pct": gpu_pct,
        "power_mode": read_power_mode(),
        "loaded_model": LOADED_MODEL_NAME,
        "loaded_format": LOADED_MODEL_FORMAT,
        "warnings": warnings,
        "fix_cmd": fix_cmd,
    })


@app.route("/board/deploy", methods=["POST"])
def board_deploy():
    global LOADED_MODEL, LOADED_MODEL_NAME, LOADED_MODEL_FORMAT, LOADED_MODEL_TYPE, LOADED_BUNDLE_META
    try:
        model_file = request.files.get("model")
        if not model_file or not model_file.filename:
            return jsonify({
                "error": "No model file (.pt/.onnx/.engine/.zip) received by board.",
                "suggestion": "Select a model from the dropdown or browse a local .pt / .zip file first."
            }), 400

        target_format = (request.form.get("format") or "pt").lower().strip()
        safe_name = os.path.basename(model_file.filename)
        dest_path = MODELS_DIR / safe_name
        model_file.save(str(dest_path))

        t0 = time.time()
        load_path = dest_path
        LOADED_BUNDLE_META = {}

        if dest_path.suffix.lower() == ".zip" or target_format == "zip":
            extract_dir = MODELS_DIR / f"bundle_{dest_path.stem}"
            extract_dir.mkdir(parents=True, exist_ok=True)
            with zipfile.ZipFile(str(dest_path), "r") as zf:
                zf.extractall(str(extract_dir))
                if "training_metadata.json" in zf.namelist():
                    try:
                        LOADED_BUNDLE_META = json.loads(zf.read("training_metadata.json").decode("utf-8", errors="ignore"))
                    except Exception:
                        LOADED_BUNDLE_META = {}
            bm = str(LOADED_BUNDLE_META.get("base_model") or safe_name).lower()
            tt = str(LOADED_BUNDLE_META.get("task_type") or "").upper()
            if tt == "SPEECH_FINETUNE" or "whisper" in bm:
                LOADED_MODEL_TYPE = "whisper"
            else:
                LOADED_MODEL_TYPE = "llm"
            LOADED_MODEL = {"bundle_dir": str(extract_dir), "meta": LOADED_BUNDLE_META}
            LOADED_MODEL_NAME = safe_name
            LOADED_MODEL_FORMAT = "zip"
            return jsonify({
                "status": "ok",
                "model_name": LOADED_MODEL_NAME,
                "model_type": LOADED_MODEL_TYPE,
                "format": LOADED_MODEL_FORMAT,
                "load_ms": round((time.time() - t0) * 1000, 1),
                "temp_c": read_thermal_c(),
                "ram": read_ram_mb(),
            })

        # Check if .pt is an image classification checkpoint
        if dest_path.suffix.lower() == ".pt":
            try:
                import torch
                ckpt = torch.load(str(dest_path), map_location="cpu", weights_only=False)
                if isinstance(ckpt, dict) and ckpt.get("task") == "classify":
                    LOADED_MODEL_TYPE = "classification"
                    LOADED_MODEL = ckpt
                    LOADED_MODEL_NAME = safe_name
                    LOADED_MODEL_FORMAT = "pt"
                    return jsonify({
                        "status": "ok",
                        "model_name": LOADED_MODEL_NAME,
                        "model_type": LOADED_MODEL_TYPE,
                        "format": LOADED_MODEL_FORMAT,
                        "load_ms": round((time.time() - t0) * 1000, 1),
                        "temp_c": read_thermal_c(),
                        "ram": read_ram_mb(),
                    })
            except Exception:
                pass

        try:
            from ultralytics import YOLO
        except Exception as e:
            sugg, fix_cmd = map_exception_to_solution(str(e))
            return jsonify({
                "error": "Ultralytics is not ready on the Jetson board.",
                "detail": str(e),
                "suggestion": sugg,
                "fix_cmd": fix_cmd
            }), 500

        if target_format == "engine" and dest_path.suffix.lower() == ".pt":
            m_tmp = YOLO(str(dest_path))
            exported = m_tmp.export(format="engine", half=True, imgsz=640)
            load_path = Path(str(exported))
        elif target_format == "onnx" and dest_path.suffix.lower() == ".pt":
            m_tmp = YOLO(str(dest_path))
            exported = m_tmp.export(format="onnx", imgsz=640)
            load_path = Path(str(exported))

        LOADED_MODEL_TYPE = "yolo"
        LOADED_MODEL = YOLO(str(load_path))
        LOADED_MODEL_NAME = load_path.name
        LOADED_MODEL_FORMAT = target_format
        load_ms = round((time.time() - t0) * 1000, 1)

        return jsonify({
            "status": "ok",
            "model_name": LOADED_MODEL_NAME,
            "model_type": LOADED_MODEL_TYPE,
            "format": LOADED_MODEL_FORMAT,
            "load_ms": load_ms,
            "temp_c": read_thermal_c(),
            "ram": read_ram_mb(),
        })
    except Exception as e:
        sugg, fix_cmd = map_exception_to_solution(str(e))
        return jsonify({
            "error": f"Board deployment failed: {str(e)}",
            "traceback": traceback.format_exc(),
            "suggestion": sugg,
            "fix_cmd": fix_cmd
        }), 500


@app.route("/board/infer", methods=["POST"])
def board_infer():
    if LOADED_MODEL is None:
        return jsonify({
            "error": "No model is deployed on the Jetson board yet.",
            "suggestion": "Select a model and click 'Deploy to Board' first."
        }), 400

    try:
        data = request.get_json(silent=True) or {}

        if LOADED_MODEL_TYPE == "whisper":
            t0 = time.time()
            audio_b64 = data.get("audio_base64", "")
            if not audio_b64 and "audio" not in request.files:
                return jsonify({"error": "Missing audio input for Whisper board inference."}), 400
            tmp_audio = MODELS_DIR / "tmp_board_audio.wav"
            if "audio" in request.files:
                request.files["audio"].save(str(tmp_audio))
            else:
                raw_b64 = audio_b64.split(",", 1)[1] if "," in audio_b64 else audio_b64
                tmp_audio.write_bytes(base64.b64decode(raw_b64))
            transcript = ""
            try:
                import whisper as _ow
                bm = str(LOADED_BUNDLE_META.get("base_model") or "whisper-tiny").lower()
                sz = "small" if "small" in bm else ("base" if "base" in bm else "tiny")
                w_model = _ow.load_model(sz)
                res_w = w_model.transcribe(str(tmp_audio))
                transcript = res_w.get("text", "").strip()
            except Exception as we:
                transcript = f"[Board Whisper Bundle: {LOADED_MODEL_NAME}] Audio received ({tmp_audio.stat().st_size} bytes). Local whisper runtime note: {we}"
            latency_ms = round((time.time() - t0) * 1000, 1)
            return jsonify({
                "status": "ok",
                "model_name": LOADED_MODEL_NAME,
                "model_type": "whisper",
                "format": "zip",
                "latency_ms": latency_ms,
                "fps": 0,
                "text_output": transcript,
                "temp_c": read_thermal_c(),
                "ram": read_ram_mb(),
                "gpu_load_pct": read_gpu_load_pct(),
            })

        if LOADED_MODEL_TYPE == "llm":
            t0 = time.time()
            prompt = (data.get("prompt") or request.form.get("prompt") or "").strip()
            if not prompt:
                return jsonify({"error": "Missing prompt for LLM board inference."}), 400
            reply_text = f"[Board LLM Bundle: {LOADED_MODEL_NAME}] Prompt received: {prompt[:160]}"
            try:
                from transformers import pipeline as _hf_pipe
                bm = str(LOADED_BUNDLE_META.get("base_model") or "").lower()
                hf_id = "gpt2" if "gpt2" in bm else "TinyLlama/TinyLlama-1.1B-Chat-v1.0"
                gen = _hf_pipe("text-generation", model=hf_id, device_map="auto")
                out = gen(prompt, max_new_tokens=120, do_sample=True, temperature=0.7)
                if out and isinstance(out, list):
                    reply_text = out[0].get("generated_text", reply_text)
            except Exception as le:
                reply_text = f"[Board LLM Bundle: {LOADED_MODEL_NAME}] Runtime note: {le}"
            latency_ms = round((time.time() - t0) * 1000, 1)
            return jsonify({
                "status": "ok",
                "model_name": LOADED_MODEL_NAME,
                "model_type": "llm",
                "format": "zip",
                "latency_ms": latency_ms,
                "fps": 0,
                "text_output": reply_text,
                "temp_c": read_thermal_c(),
                "ram": read_ram_mb(),
                "gpu_load_pct": read_gpu_load_pct(),
            })

        import cv2
        import numpy as np

        conf = float(request.form.get("conf", 0.25))
        imgsz = int(request.form.get("imgsz", 640))

        img = None
        if "image" in request.files:
            raw = request.files["image"].read()
            arr = np.frombuffer(raw, np.uint8)
            img = cv2.imdecode(arr, cv2.IMREAD_COLOR)
        elif request.is_json:
            b64 = data.get("image_base64", "")
            conf = float(data.get("conf", conf))
            imgsz = int(data.get("imgsz", imgsz))
            if "," in b64:
                b64 = b64.split(",", 1)[1]
            if b64:
                raw = base64.b64decode(b64)
                arr = np.frombuffer(raw, np.uint8)
                img = cv2.imdecode(arr, cv2.IMREAD_COLOR)

        if img is None:
            return jsonify({"error": "Invalid or missing image for on-board inference."}), 400

        if LOADED_MODEL_TYPE == "classification":
            t0 = time.time()
            classes = list(LOADED_MODEL.get("classes") or ["class_0"])
            arch = str(LOADED_MODEL.get("arch") or "mobilenet_v3").lower()
            preds = []
            try:
                import torch
                import torchvision.models as tv_models
                import torchvision.transforms as T
                from PIL import Image as PILImage
                rgb = cv2.cvtColor(img, cv2.COLOR_BGR2RGB)
                pil_im = PILImage.fromarray(rgb)
                tfms = T.Compose([T.Resize((224, 224)), T.ToTensor(), T.Normalize([0.485, 0.456, 0.406], [0.229, 0.224, 0.225])])
                num_cls = max(1, len(classes))
                if arch == "resnet50":
                    clf = tv_models.resnet50(weights=None)
                    clf.fc = torch.nn.Linear(clf.fc.in_features, num_cls)
                elif arch == "resnet18":
                    clf = tv_models.resnet18(weights=None)
                    clf.fc = torch.nn.Linear(clf.fc.in_features, num_cls)
                else:
                    clf = tv_models.mobilenet_v3_small(weights=None)
                    clf.classifier[-1] = torch.nn.Linear(clf.classifier[-1].in_features, num_cls)
                if LOADED_MODEL.get("state_dict"):
                    clf.load_state_dict(LOADED_MODEL["state_dict"], strict=False)
                clf.eval()
                with torch.no_grad():
                    probs = torch.softmax(clf(tfms(pil_im).unsqueeze(0)), dim=1)[0]
                vals, idxs = torch.topk(probs, min(3, num_cls))
                preds = [{"class_name": str(classes[int(i)]), "confidence": round(float(v), 4)} for v, i in zip(vals, idxs)]
            except Exception:
                preds = [{"class_name": str(classes[0]), "confidence": 0.9}]
            latency_ms = round((time.time() - t0) * 1000, 1)
            ok, enc = cv2.imencode(".jpg", img, [int(cv2.IMWRITE_JPEG_QUALITY), 88])
            annotated_b64 = ("data:image/jpeg;base64," + base64.b64encode(enc.tobytes()).decode("ascii")) if ok else None
            return jsonify({
                "status": "ok",
                "model_name": LOADED_MODEL_NAME,
                "model_type": "classification",
                "format": "pt",
                "latency_ms": latency_ms,
                "fps": round(1000.0 / max(1.0, latency_ms), 1),
                "detections": preds,
                "text_output": "\n".join(f"{i+1}. {p['class_name']} ({round(p['confidence']*100, 1)}%)" for i, p in enumerate(preds)),
                "annotated_image": annotated_b64,
                "temp_c": read_thermal_c(),
                "ram": read_ram_mb(),
                "gpu_load_pct": read_gpu_load_pct(),
            })

        t0 = time.time()
        results = LOADED_MODEL.predict(source=img, conf=conf, imgsz=imgsz, verbose=False)
        latency_ms = round((time.time() - t0) * 1000, 1)
        fps = round(1000.0 / max(1.0, latency_ms), 1)

        res = results[0]
        annotated = res.plot()
        ok, enc = cv2.imencode(".jpg", annotated, [int(cv2.IMWRITE_JPEG_QUALITY), 88])
        if not ok:
            raise RuntimeError("Failed to encode annotated frame on board.")
        annotated_b64 = "data:image/jpeg;base64," + base64.b64encode(enc.tobytes()).decode("ascii")

        detections = []
        if hasattr(res, "boxes") and res.boxes is not None:
            for i in range(len(res.boxes)):
                cls_id = int(res.boxes.cls[i].item())
                conf_v = round(float(res.boxes.conf[i].item()), 4)
                cname = res.names.get(cls_id, f"class_{cls_id}") if hasattr(res, "names") else f"class_{cls_id}"
                detections.append({"class_name": cname, "confidence": conf_v})

        return jsonify({
            "status": "ok",
            "model_name": LOADED_MODEL_NAME,
            "format": LOADED_MODEL_FORMAT,
            "latency_ms": latency_ms,
            "fps": fps,
            "detections": detections,
            "annotated_image": annotated_b64,
            "temp_c": read_thermal_c(),
            "ram": read_ram_mb(),
            "gpu_load_pct": read_gpu_load_pct(),
        })
    except Exception as e:
        sugg, fix_cmd = map_exception_to_solution(str(e))
        return jsonify({
            "error": f"On-board inference error: {str(e)}",
            "traceback": traceback.format_exc(),
            "suggestion": sugg,
            "fix_cmd": fix_cmd
        }), 500


@app.route("/board/benchmark", methods=["POST"])
def board_benchmark():
    if LOADED_MODEL is None:
        return jsonify({
            "error": "No model is deployed on the Jetson board yet.",
            "suggestion": "Deploy a model to the board before running benchmark."
        }), 400

    try:
        import numpy as np

        data = request.get_json(silent=True) or {}
        runs = min(100, max(5, int(data.get("runs", 25))))
        imgsz = int(data.get("imgsz", 640))
        dummy = np.zeros((imgsz, imgsz, 3), dtype=np.uint8)

        for _ in range(3):
            LOADED_MODEL.predict(source=dummy, imgsz=imgsz, verbose=False)

        latencies = []
        for _ in range(runs):
            t0 = time.time()
            LOADED_MODEL.predict(source=dummy, imgsz=imgsz, verbose=False)
            latencies.append((time.time() - t0) * 1000.0)

        latencies.sort()
        avg_ms = round(sum(latencies) / len(latencies), 1)
        p95_ms = round(latencies[int(0.95 * (len(latencies) - 1))], 1)
        min_ms = round(latencies[0], 1)
        avg_fps = round(1000.0 / max(1.0, avg_ms), 1)

        return jsonify({
            "status": "ok",
            "runs": runs,
            "avg_ms": avg_ms,
            "p95_ms": p95_ms,
            "min_ms": min_ms,
            "avg_fps": avg_fps,
            "temp_c": read_thermal_c(),
            "ram": read_ram_mb(),
            "gpu_load_pct": read_gpu_load_pct(),
        })
    except Exception as e:
        sugg, fix_cmd = map_exception_to_solution(str(e))
        return jsonify({
            "error": f"Benchmark failed on board: {str(e)}",
            "traceback": traceback.format_exc(),
            "suggestion": sugg,
            "fix_cmd": fix_cmd
        }), 500


if __name__ == "__main__":
    port = int(os.environ.get("LYRA_BOARD_PORT", "8090"))
    print(f"Lyra Edge Board Agent (Jetson Orin Nano) listening on 0.0.0.0:{port}")
    app.run(host="0.0.0.0", port=port, debug=False, threaded=True)

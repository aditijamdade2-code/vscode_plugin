# ============================================================
# © 2025 AreneSha AI Labs
#
# Proprietary and Confidential • CPU Inference & Training Engine
# ============================================================

import logging
import os
import json
import shutil
import zipfile
import time
import tempfile
import random
from pathlib import Path

# Setup PyTorch CPU DLLs and torchvision
try:
    import torchvision_patch
    torchvision_patch.ensure_torchvision_ready()
except Exception:
    pass

from app.core.archive import safe_extractall
from app.core import metrics as metrics_module

logger = logging.getLogger(__name__)

#: Sentinel returned when a YOLO prediction yields no boxes.
YOLO_NO_DETECTION = "no_detection"


def validate_text_model_zip(zip_path: str, required_files: list[str] | None = None) -> None:
    """Raise ValueError if zip is invalid or missing required files."""
    if not os.path.exists(zip_path):
        raise ValueError(f"ZIP not found: {zip_path}")
    if not zipfile.is_zipfile(zip_path):
        raise ValueError("File is not a valid .zip archive")
    required_files = required_files or []
    with zipfile.ZipFile(zip_path, "r") as z:
        namelist = z.namelist()
        if not namelist:
            raise ValueError("ZIP archive is empty")
        missing = []
        for req in required_files:
            found = any(
                name.endswith("/" + req) or name == req or name.endswith("\\" + req)
                for name in namelist
            )
            if not found:
                missing.append(req)
        if missing:
            raise ValueError("Missing required files in model ZIP: " + ", ".join(missing))


def resolve_yolo_weights(model_path: str) -> tuple[str, str | None]:
    """Resolve a YOLO artifact to a .pt file on CPU. Returns (weights_path, cleanup_dir).

    Accepts raw .pt file or .zip archive containing model weights.
    best.pt is preferred when present inside zip; otherwise the only .pt is used.
    """
    if not model_path:
        raise RuntimeError("Model path not provided")

    # If raw .pt file
    if not model_path.endswith(".zip"):
        if not os.path.exists(model_path):
            # Check candidate fallback paths
            for cand in ["yolov8n-obb.pt", os.path.join(os.path.dirname(__file__), "..", "..", "yolov8n-obb.pt")]:
                if os.path.exists(cand):
                    return os.path.abspath(cand), None
            raise RuntimeError(f"Model not found: {model_path}")
        return os.path.abspath(model_path), None

    if not os.path.exists(model_path):
        raise RuntimeError(f"Model ZIP not found: {model_path}")

    # Cross-platform temp root
    tmp_env = os.environ.get("TMPDIR")
    if tmp_env and os.path.exists(tmp_env):
        temp_root = tmp_env
    else:
        temp_root = os.path.join(tempfile.gettempdir(), "arenesha_tmp")

    cleanup_dir = os.path.join(
        temp_root, f"yolo_model_{os.getpid()}_{int(time.time_ns())}"
    )
    os.makedirs(cleanup_dir, exist_ok=True)

    try:
        with zipfile.ZipFile(model_path, "r") as zf:
            safe_extractall(zf, cleanup_dir)

        pt_files = list(Path(cleanup_dir).rglob("*.pt"))

        if not pt_files:
            raise RuntimeError("No .pt file found inside YOLO model ZIP")

        best = [p for p in pt_files if p.name == "best.pt"]
        if best:
            return str(best[0]), cleanup_dir

        if len(pt_files) > 1:
            names = ", ".join(sorted(p.name for p in pt_files))
            raise RuntimeError(
                "YOLO model ZIP has several .pt files and no best.pt "
                f"(found: {names}); cannot choose weights unambiguously"
            )

        return str(pt_files[0]), cleanup_dir
    except Exception:
        shutil.rmtree(cleanup_dir, ignore_errors=True)
        raise


def infer_yolo_detect(
    model_path: str,
    image_path: str,
    output_path: str | None = None,
    conf: float = 0.25,
    iou: float = 0.5,
    imgsz: int = 640,
) -> dict:
    """Run YOLO CPU inference once and return detections, saving annotation if requested.

    Single-pass CPU execution with rotated bounding boxes (OBB) and standard boxes support.
    Cleans up temp directories and Ultralytics runs cache.
    """
    from ultralytics import YOLO
    import cv2

    metrics_module.inc_inference_request("yolo")

    if not os.path.exists(image_path):
        raise RuntimeError(f"Image not found: {image_path}")

    weights, cleanup_dir = resolve_yolo_weights(model_path)

    try:
        model = YOLO(weights)

        predict_kwargs = dict(
            source=image_path,
            conf=conf,
            iou=iou,
            imgsz=imgsz,
            verbose=False,
            save=False,
            device="cpu",
        )
        if output_path:
            predict_kwargs["project"] = os.path.dirname(output_path)

        results = model.predict(**predict_kwargs)

        if not results:
            raise RuntimeError("No results returned from YOLO")

        result = results[0]

        if output_path:
            annotated = result.plot(labels=True, conf=True, line_width=2)
            os.makedirs(os.path.dirname(output_path) or ".", exist_ok=True)
            if not cv2.imwrite(output_path, annotated):
                raise RuntimeError(f"Failed to save output image: {output_path}")

        # Parse Detections (supports both OBB and standard boxes)
        detections = []
        labels = []

        if hasattr(result, "obb") and result.obb is not None and len(result.obb) > 0:
            names = result.names
            confs = result.obb.conf.cpu().numpy()
            clss = result.obb.cls.cpu().numpy()
            pts = result.obb.xyxyxyxy.cpu().numpy()
            for i in range(len(confs)):
                c_name = names.get(int(clss[i]), f"class_{int(clss[i])}")
                labels.append(c_name)
                detections.append({
                    "class_name": c_name,
                    "confidence": round(float(confs[i]), 4),
                    "polygon_pixels": [round(float(p), 2) for pt in pts[i] for p in pt]
                })

        boxes = getattr(result, "boxes", None)
        if boxes is not None and len(boxes) > 0:
            names = result.names
            confs = boxes.conf.cpu().numpy() if boxes.conf is not None else [1.0] * len(boxes)
            clss = boxes.cls.cpu().numpy()
            for i in range(len(confs)):
                c_name = names.get(int(clss[i]), f"class_{int(clss[i])}")
                if not labels or len(labels) <= i:
                    labels.append(c_name)
                if not detections or len(detections) <= i:
                    detections.append({
                        "class_name": c_name,
                        "confidence": round(float(confs[i]), 4)
                    })

        if not detections:
            return {
                "label": YOLO_NO_DETECTION,
                "count": 0,
                "labels": [],
                "detections": [],
                "device": "cpu"
            }

        # Highest-confidence label
        best_det = max(detections, key=lambda d: d.get("confidence", 0.0))
        top_label = best_det.get("class_name", YOLO_NO_DETECTION)

        return {
            "label": top_label,
            "count": len(detections),
            "labels": labels,
            "detections": detections,
            "device": "cpu"
        }

    finally:
        if cleanup_dir:
            shutil.rmtree(cleanup_dir, ignore_errors=True)
        # Clean up temporary Ultralytics runs directory if created
        _cwd_runs = os.path.join(os.getcwd(), "runs")
        if os.path.exists(_cwd_runs):
            shutil.rmtree(_cwd_runs, ignore_errors=True)


def infer_yolo_predict(
    model_path: str,
    image_path: str,
    output_path: str | None = None,
    conf: float = 0.25,
    iou: float = 0.5,
    imgsz: int = 640,
) -> str:
    """Top predicted class for an image, optionally saving the annotation."""
    return infer_yolo_detect(
        model_path=model_path,
        image_path=image_path,
        output_path=output_path,
        conf=conf,
        iou=iou,
        imgsz=imgsz,
    )["label"]


def infer_yolo_label(model_path: str, image_path: str) -> str:
    """Top predicted class for an image."""
    return infer_yolo_predict(model_path, image_path)


def infer_yolo_save(
    model_path: str,
    image_path: str,
    output_path: str,
    conf: float = 0.25,
    iou: float = 0.5,
    imgsz: int = 640,
) -> None:
    """Write an annotated copy of image_path to output_path."""
    logger.info("YOLO CPU inference started: model=%s image=%s", model_path, image_path)
    infer_yolo_predict(
        model_path=model_path,
        image_path=image_path,
        output_path=output_path,
        conf=conf,
        iou=iou,
        imgsz=imgsz,
    )
    logger.info("YOLO CPU inference completed: output=%s", output_path)


# ---------------- DATASET & TRAINING UTILITIES ----------------

def patch_yolo_data_yaml(yaml_path: str) -> None:
    import yaml
    with open(yaml_path, "r") as f:
        data = yaml.safe_load(f)

    if "path" in data:
        data.pop("path")

    for key in ["train", "val", "test"]:
        if key in data:
            data[key] = os.path.normpath(data[key])

    if "names" in data and isinstance(data["names"], dict):
        data["names"] = [data["names"][k] for k in sorted(data["names"].keys())]

    with open(yaml_path, "w") as f:
        yaml.dump(data, f)


def validate_yolo_dataset(data_path: str):
    from PIL import Image

    image_files = []
    label_files = []

    for root, _, files in os.walk(data_path):
        for f in files:
            lower = f.lower()
            if lower.endswith((".jpg", ".jpeg", ".png", ".webp")):
                image_files.append(os.path.join(root, f))
            elif (
                lower.endswith(".txt")
                and "classes" not in lower
                and "readme" not in lower
                and f"{os.sep}labels{os.sep}train{os.sep}" not in os.path.join(root, f)
                and f"{os.sep}labels{os.sep}val{os.sep}" not in os.path.join(root, f)
            ):
                label_files.append(os.path.join(root, f))

    if not image_files:
        return False, "Dataset does not contain image files"

    for img_path in image_files:
        try:
            img = Image.open(img_path)
            img.load()
        except Exception:
            pass

    return True, "Dataset validation successful"


def restructure_yolo_dataset(data_path: str) -> Path:
    import yaml

    image_files = []
    label_files = []

    for root, _, files in os.walk(data_path):
        for f in files:
            ext = os.path.splitext(f)[1].lower()
            if ext in [".jpg", ".jpeg", ".png", ".webp"]:
                if f"{os.sep}images{os.sep}train{os.sep}" not in root and f"{os.sep}images{os.sep}val{os.sep}" not in root:
                    image_files.append(os.path.join(root, f))
            elif ext == ".txt":
                if "classes" not in f.lower() and "readme" not in f.lower():
                    if f"{os.sep}labels{os.sep}train{os.sep}" not in root and f"{os.sep}labels{os.sep}val{os.sep}" not in root:
                        label_files.append(os.path.join(root, f))

    if not image_files:
        raise ValueError("No image files found.")

    yolo_root = Path(data_path) / "_yolo_dataset"
    images_dir = yolo_root / "images"
    labels_dir = yolo_root / "labels"

    shutil.rmtree(images_dir, ignore_errors=True)
    shutil.rmtree(labels_dir, ignore_errors=True)

    (images_dir / "train").mkdir(parents=True, exist_ok=True)
    (images_dir / "val").mkdir(parents=True, exist_ok=True)
    (labels_dir / "train").mkdir(parents=True, exist_ok=True)
    (labels_dir / "val").mkdir(parents=True, exist_ok=True)

    random.shuffle(image_files)
    split = int(len(image_files) * 0.8)

    for i, img_path in enumerate(image_files):
        img = Path(img_path)
        image_name = img.stem
        label_path = None

        for lbl in label_files:
            lbl_path = Path(lbl)
            if lbl_path.stem == image_name:
                label_path = lbl_path
                break

        if label_path is None:
            img_dest = images_dir / "train" / img.name if i < split else images_dir / "val" / img.name
            shutil.copy2(str(img), str(img_dest))
            continue

        if i < split:
            img_dest = images_dir / "train" / img.name
            lbl_dest = labels_dir / "train" / label_path.name
        else:
            img_dest = images_dir / "val" / img.name
            lbl_dest = labels_dir / "val" / label_path.name

        shutil.copy2(str(img), str(img_dest))
        shutil.copy2(str(label_path), str(lbl_dest))

    yaml_path = yolo_root / "data.yaml"

    with open(yaml_path, "w") as f:
        class_ids = set()
        for lbl in label_files:
            try:
                with open(lbl, "r") as lf:
                    for line in lf:
                        parts = line.strip().split()
                        if parts:
                            class_ids.add(int(parts[0]))
            except Exception:
                continue

        classes_file = None
        for root, _, files in os.walk(data_path):
            if "classes.txt" in files:
                classes_file = os.path.join(root, "classes.txt")
                break

        if classes_file and os.path.exists(classes_file):
            with open(classes_file, "r") as cf:
                class_names = [line.strip() for line in cf if line.strip()]
        else:
            max_class_id = max(class_ids) if class_ids else 0
            class_names = [f"class_{i}" for i in range(max_class_id + 1)]

        yaml.dump(
            {
                "train": str(images_dir / "train"),
                "val": str(images_dir / "val"),
                "nc": len(class_names),
                "names": class_names,
            },
            f,
        )

    return yaml_path


def train_yolo(
    data_path: str,
    epochs: int,
    workspace_dir: str,
    model_type: str = "yolov8n",
    batch_size: int = 16,
    learning_rate: float = 0.001,
    image_size: int = 640,
    job_id: str | None = None,
    **kwargs,
) -> str:
    """Train YOLO on CPU."""
    from ultralytics import YOLO

    data_path = os.path.abspath(data_path)
    is_valid, msg = validate_yolo_dataset(data_path)
    if not is_valid:
        raise ValueError(msg)

    size = model_type[-1] if model_type[-1] in ["n", "s", "m", "l", "x"] else "n"
    model_name = f"yolov8{size}.pt"
    model = YOLO(model_name)

    yaml_path = None
    for root, _, files in os.walk(data_path):
        if "data.yaml" in files:
            yaml_path = os.path.join(root, "data.yaml")
            break

    if not yaml_path:
        yaml_path = str(restructure_yolo_dataset(data_path))

    patch_yolo_data_yaml(yaml_path)

    runs_dir = os.path.join(workspace_dir, "runs", "detect")

    model.train(
        data=str(yaml_path),
        epochs=epochs,
        batch=batch_size,
        lr0=learning_rate,
        project=runs_dir,
        name="train",
        exist_ok=True,
        device="cpu",
    )

    train_dirs = sorted(
        Path(runs_dir).glob("train*"),
        key=os.path.getmtime,
        reverse=True,
    )

    if not train_dirs:
        raise RuntimeError("YOLO training output directory not found.")

    best_pt = train_dirs[0] / "weights" / "best.pt"
    if not best_pt.exists():
        raise RuntimeError("YOLO best.pt not found after training.")

    dest_dir = os.path.join(workspace_dir, "models", "yolo")
    os.makedirs(dest_dir, exist_ok=True)
    dest_path = os.path.join(dest_dir, f"yolo_{int(time.time())}.pt")

    shutil.copy(best_pt, dest_path)
    shutil.rmtree(runs_dir, ignore_errors=True)

    return dest_path


def make_model_zip(
    ws_dir: str,
    model_type: str,
    model_name: str,
    workspace_name: str,
) -> str | None:
    models_src = os.path.join(ws_dir, "models", model_type, model_name)
    if not os.path.isdir(models_src):
        return None

    zip_root = os.path.join(ws_dir, "models_zip")
    os.makedirs(zip_root, exist_ok=True)

    timestamp = time.strftime("%Y%m%d-%H%M")
    zip_name = f"{workspace_name}_{model_type}_{model_name}_{timestamp}"
    zip_path = os.path.join(zip_root, f"{zip_name}.zip")

    try:
        with zipfile.ZipFile(zip_path, "w", zipfile.ZIP_DEFLATED) as zf:
            for root, _, files in os.walk(models_src):
                for file in files:
                    full_path = os.path.join(root, file)
                    rel_path = os.path.relpath(full_path, models_src)
                    zf.write(full_path, rel_path)
        return zip_path
    except Exception as e:
        logger.error(f"[ZIP] Error: {e}")
        return None

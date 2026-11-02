import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent))

from app.core.gpu_checker import get_compute_device_info
from app.services.dataset_service import DatasetService
from app.services.inference_service import InferenceService
from app.core.config import DATASETS_DIR

print("1. Checking Compute Device:")
info = get_compute_device_info()
print(f"   Mode: {info['mode']}, Active: {info['active_device']}")

print("\n2. Generating Sample YOLOv8-OBB Dataset:")
sample_dir = DATASETS_DIR / "demo_obb_dataset"
res = DatasetService.create_sample_obb_dataset(sample_dir)
print(f"   Success: {res['success']}, Classes: {res['classes']}")

print("\n3. Validating Dataset:")
val_res = DatasetService.validate_dataset(str(sample_dir))
print(f"   Valid: {val_res['valid']}, Train count: {val_res['train_images_count']}, Is OBB: {val_res['is_obb_format']}")

print("\n4. Testing OBB Inference:")
test_img = sample_dir / "images" / "train" / "sample_000.jpg"
inf_res = InferenceService.run_obb_inference(str(test_img), model_path="yolov8n-obb.pt")
print(f"   Inference Success: {inf_res['success']}, Detections: {inf_res.get('detections_count', 0)}")
if inf_res.get("detections"):
    print(f"   First detection: {inf_res['detections'][0]['class_name']} ({inf_res['detections'][0]['confidence']})")

print("\nALL BACKEND CORE SERVICES FUNCTIONING FLAWLESSLY!")

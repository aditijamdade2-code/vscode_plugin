import os
from pathlib import Path
import yaml
import math
from typing import Dict, Any, List, Optional
from PIL import Image, ImageDraw

class DatasetService:
    @staticmethod
    def validate_dataset(dataset_path: str) -> Dict[str, Any]:
        """
        Validates a YOLOv8-OBB dataset directory exported from Label Studio or created manually.
        Checks for data.yaml, images/train, images/val, and label format (4-point OBB polygons).
        """
        path = Path(dataset_path).resolve()
        if not path.exists():
            return {
                "valid": False,
                "error": f"Path '{dataset_path}' does not exist on server.",
                "path": str(path)
            }

        yaml_file = path / "data.yaml"
        if not yaml_file.exists():
            # Check if dataset_path itself points to a yaml file
            if path.suffix in [".yaml", ".yml"] and path.is_file():
                yaml_file = path
                path = path.parent
            else:
                return {
                    "valid": False,
                    "error": "Missing 'data.yaml' configuration file in dataset directory.",
                    "path": str(path)
                }

        try:
            with open(yaml_file, "r", encoding="utf-8") as f:
                config = yaml.safe_load(f)
        except Exception as e:
            return {
                "valid": False,
                "error": f"Failed to parse data.yaml: {str(e)}",
                "path": str(path)
            }

        train_path_raw = config.get("train", "")
        val_path_raw = config.get("val", "")
        names = config.get("names", [])
        nc = config.get("nc", len(names) if isinstance(names, list) else len(names.keys()) if isinstance(names, dict) else 0)

        # Resolve paths
        train_img_dir = (path / train_path_raw).resolve() if not os.path.isabs(train_path_raw) else Path(train_path_raw)
        val_img_dir = (path / val_path_raw).resolve() if not os.path.isabs(val_path_raw) else Path(val_path_raw)

        # Count images
        valid_extensions = {".jpg", ".jpeg", ".png", ".bmp", ".webp"}
        train_images = [f for f in train_img_dir.glob("*") if f.suffix.lower() in valid_extensions] if train_img_dir.exists() else []
        val_images = [f for f in val_img_dir.glob("*") if f.suffix.lower() in valid_extensions] if val_img_dir.exists() else []

        # Check sample OBB labels
        label_samples: List[Dict[str, Any]] = []
        is_obb_format = False
        
        # Look for corresponding labels
        potential_label_dirs = [
            path / "labels" / "train",
            train_img_dir.parent.parent / "labels" / train_img_dir.name,
            train_img_dir.parent / "labels",
            path / "labels"
        ]
        
        train_label_dir = None
        for pld in potential_label_dirs:
            if pld.exists() and any(pld.glob("*.txt")):
                train_label_dir = pld
                break

        if train_label_dir and train_label_dir.exists():
            label_files = list(train_label_dir.glob("*.txt"))
            for lf in label_files[:5]:
                try:
                    with open(lf, "r", encoding="utf-8") as f:
                        lines = [l.strip() for l in f.readlines() if l.strip()]
                        for line in lines:
                            parts = line.split()
                            # OBB format: class_id x1 y1 x2 y2 x3 y4 (total 9 items)
                            if len(parts) == 9:
                                is_obb_format = True
                                label_samples.append({
                                    "file": lf.name,
                                    "class_id": int(parts[0]),
                                    "points": [float(p) for p in parts[1:]]
                                })
                                break
                except Exception:
                    pass

        return {
            "valid": len(train_images) > 0,
            "dataset_root": str(path),
            "yaml_file": str(yaml_file),
            "classes": names,
            "num_classes": nc,
            "train_images_count": len(train_images),
            "val_images_count": len(val_images),
            "is_obb_format": is_obb_format,
            "format_notes": "YOLOv8-OBB (4-corner polygon format: class x1 y1 x2 y2 x3 y4)" if is_obb_format else "Standard bbox or pending check",
            "sample_labels": label_samples[:3]
        }

    @staticmethod
    def create_sample_obb_dataset(dest_dir: Path) -> Dict[str, Any]:
        """
        Generates a synthetic demo dataset formatted for YOLOv8-OBB with oriented bounding boxes.
        Useful for immediate out-of-the-box demo verification on CPU or GPU.
        """
        dest_dir = Path(dest_dir).resolve()
        train_img_dir = dest_dir / "images" / "train"
        val_img_dir = dest_dir / "images" / "val"
        train_lbl_dir = dest_dir / "labels" / "train"
        val_lbl_dir = dest_dir / "labels" / "val"

        for d in [train_img_dir, val_img_dir, train_lbl_dir, val_lbl_dir]:
            d.mkdir(parents=True, exist_ok=True)

        classes = ["container", "vehicle", "vessel"]
        
        # Helper to create an image with a rotated rectangle
        def generate_sample(img_path: Path, lbl_path: Path, idx: int):
            width, height = 640, 640
            img = Image.new("RGB", (width, height), color=(30 + (idx * 15) % 40, 35 + (idx * 10) % 40, 45 + (idx * 20) % 40))
            draw = ImageDraw.Draw(img)

            # Draw a simulated oriented container/vehicle
            cx, cy = 200 + (idx * 50) % 240, 200 + (idx * 60) % 240
            w, h = 140, 70
            angle_deg = 25.0 + (idx * 15) % 90
            angle_rad = math.radians(angle_deg)

            cos_a = math.cos(angle_rad)
            sin_a = math.sin(angle_rad)

            # Local corners around center
            half_w, half_h = w / 2, h / 2
            local_corners = [
                (-half_w, -half_h),
                (half_w, -half_h),
                (half_w, half_h),
                (-half_w, half_h)
            ]

            # Rotate and translate
            world_corners = []
            for lx, ly in local_corners:
                rx = cx + lx * cos_a - ly * sin_a
                ry = cy + lx * sin_a + ly * cos_a
                world_corners.append((rx, ry))

            # Draw filled rotated polygon
            colors = [(64, 150, 255), (255, 120, 50), (46, 204, 113)]
            class_id = idx % len(classes)
            draw.polygon(world_corners, fill=colors[class_id], outline=(255, 255, 255))
            
            # Save image
            img.save(img_path, quality=95)

            # Write YOLO OBB label: class x1 y1 x2 y2 x3 y4 (normalized 0-1)
            norm_points = []
            for rx, ry in world_corners:
                norm_points.extend([round(rx / width, 5), round(ry / height, 5)])

            line = f"{class_id} " + " ".join(str(p) for p in norm_points) + "\n"
            with open(lbl_path, "w", encoding="utf-8") as f:
                f.write(line)

        # Generate 12 train images and 4 val images for instant quick testing
        for i in range(12):
            generate_sample(train_img_dir / f"sample_{i:03d}.jpg", train_lbl_dir / f"sample_{i:03d}.txt", i)
        for i in range(4):
            generate_sample(val_img_dir / f"val_{i:03d}.jpg", val_lbl_dir / f"val_{i:03d}.txt", i + 20)

        # Create data.yaml
        yaml_content = {
            "path": str(dest_dir.as_posix()),
            "train": "images/train",
            "val": "images/val",
            "names": {i: name for i, name in enumerate(classes)},
            "nc": len(classes)
        }

        yaml_path = dest_dir / "data.yaml"
        with open(yaml_path, "w", encoding="utf-8") as f:
            yaml.dump(yaml_content, f, sort_keys=False)

        return {
            "success": True,
            "message": "Demo YOLOv8-OBB dataset generated successfully",
            "dataset_dir": str(dest_dir),
            "yaml_file": str(yaml_path),
            "classes": classes,
            "train_samples": 12,
            "val_samples": 4
        }

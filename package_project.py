import os
import shutil
import zipfile
from pathlib import Path

WORKSPACE = Path(__file__).resolve().parent
HOME = Path.home()
DEST_DESKTOP = HOME / "Desktop" / "Lyra_AI_Package.zip"
DEST_DOWNLOADS = HOME / "Downloads" / "Lyra_AI_Package.zip"
DEST_STATIC = WORKSPACE / "backend" / "static" / "Lyra_AI_Package.zip"

EXCLUDE_DIRS = {"node_modules", ".git", ".vscode-test", ".system_generated", ".tempmediaStorage", "__pycache__", "outputs", "tmp_det", "runs", "extracted_*", "models_ocr"}
EXCLUDE_EXTS = {".pyc", ".log", ".tmp"}

print("Packaging project into zip...")
temp_zip = WORKSPACE / "backend" / "static" / "temp_package.zip"

with zipfile.ZipFile(temp_zip, "w", zipfile.ZIP_DEFLATED) as zf:
    for root, dirs, files in os.walk(WORKSPACE):
        # Prune excluded directories
        dirs[:] = [d for d in dirs if d not in EXCLUDE_DIRS]
        
        for file in files:
            file_path = Path(root) / file
            if file_path.suffix.lower() in EXCLUDE_EXTS:
                continue
            if file_path == temp_zip or file == "Lyra_AI_Package.zip":
                continue
            rel_path = file_path.relative_to(WORKSPACE)
            zf.write(file_path, arcname=str(rel_path))

# Copy to final destinations
DEST_STATIC.parent.mkdir(parents=True, exist_ok=True)
shutil.copyfile(temp_zip, DEST_STATIC)
print(f"Created: {DEST_STATIC} ({round(DEST_STATIC.stat().st_size / (1024*1024), 2)} MB)")

for dest in [DEST_DESKTOP, DEST_DOWNLOADS]:
    try:
        if dest.parent.exists():
            shutil.copyfile(temp_zip, dest)
            print(f"Created: {dest} ({round(dest.stat().st_size / (1024*1024), 2)} MB)")
    except Exception as e:
        pass

try:
    if os.path.exists(temp_zip):
        os.remove(temp_zip)
except Exception:
    pass

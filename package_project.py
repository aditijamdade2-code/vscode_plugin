import os
import shutil
import zipfile
from pathlib import Path

WORKSPACE = Path(r"c:\Users\Admin\Desktop\vs_code_plugin_for_lyra")
DEST_DESKTOP = Path(r"C:\Users\Admin\Desktop\Lyra_AI_Package.zip")
DEST_DOWNLOADS = Path(r"C:\Users\Admin\Downloads\Lyra_AI_Package.zip")
DEST_STATIC = WORKSPACE / "backend" / "static" / "Lyra_AI_Package.zip"

EXCLUDE_DIRS = {"node_modules", ".git", ".vscode-test", ".system_generated", ".tempmediaStorage", "__pycache__"}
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
shutil.copyfile(temp_zip, DEST_DESKTOP)
shutil.copyfile(temp_zip, DEST_DOWNLOADS)
shutil.copyfile(temp_zip, DEST_STATIC)
try:
    if os.path.exists(temp_zip):
        os.remove(temp_zip)
except Exception:
    pass

print(f"Created: {DEST_DESKTOP} ({round(DEST_DESKTOP.stat().st_size / (1024*1024), 2)} MB)")
print(f"Created: {DEST_DOWNLOADS} ({round(DEST_DOWNLOADS.stat().st_size / (1024*1024), 2)} MB)")
print(f"Created: {DEST_STATIC} ({round(DEST_STATIC.stat().st_size / (1024*1024), 2)} MB)")

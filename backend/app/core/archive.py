import os
import zipfile

def safe_extractall(zf: zipfile.ZipFile, target_dir: str) -> None:
    """Extract all files from zip archive safely, preventing zip-slip path traversal."""
    target_dir = os.path.abspath(target_dir)
    for member in zf.namelist():
        member_path = os.path.abspath(os.path.join(target_dir, member))
        if not member_path.startswith(target_dir + os.sep) and member_path != target_dir:
            raise RuntimeError(f"Attempted Path Traversal in Zip File: {member}")
    zf.extractall(target_dir)

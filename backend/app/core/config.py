import os
from pathlib import Path

# Base Paths
BACKEND_ROOT = Path(__file__).resolve().parent.parent.parent
DATA_DIR = BACKEND_ROOT / "data"
DATASETS_DIR = DATA_DIR / "datasets"
MODELS_DIR = DATA_DIR / "models"
RUNS_DIR = DATA_DIR / "runs"
UPLOADS_DIR = DATA_DIR / "uploads"
STATIC_DIR = BACKEND_ROOT / "app" / "static"

for directory in [DATASETS_DIR, MODELS_DIR, RUNS_DIR, UPLOADS_DIR, STATIC_DIR]:
    directory.mkdir(parents=True, exist_ok=True)

# Default Server Configuration
HOST = os.getenv("LYRA_HOST", "0.0.0.0")
PORT = int(os.getenv("LYRA_PORT", "8000"))

# Allowed CORS Origins
CORS_ORIGINS = [
    "http://localhost:8000",
    "http://127.0.0.1:8000",
    "http://localhost:3000",
    "vscode-webview://*",
    "*"
]

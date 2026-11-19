#!/usr/bin/env python3
"""
Universal Cross-Platform Runner for Lyra AI Platform
Works on Windows, macOS, and Linux out of the box.

Usage:
    python run_app.py   (or: python3 run_app.py)
"""
import os
import sys
import time
import socket
import subprocess
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent
BACKEND_DIR = ROOT_DIR / "backend"

def free_port(port: int = 8000):
    """Cross-platform port freeing for Windows, macOS, and Linux."""
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        if s.connect_ex(("127.0.0.1", port)) != 0:
            return  # Port is free

    print(f"Port {port} is in use. Releasing port...")
    if sys.platform == "win32":
        subprocess.run(
            f'for /f "tokens=5" %a in (\'netstat -aon ^| findstr :{port} ^| findstr LISTENING\') do taskkill /F /PID %a',
            shell=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL
        )
    else:
        # macOS & Linux
        try:
            res = subprocess.run(["lsof", "-ti", f":{port}"], capture_output=True, text=True)
            if res.stdout.strip():
                for pid in res.stdout.strip().split():
                    if pid != str(os.getpid()):
                        try:
                            os.kill(int(pid), 9)
                        except Exception:
                            pass
        except Exception:
            pass
        if sys.platform.startswith("linux"):
            try:
                subprocess.run(["fuser", "-k", f"{port}/tcp"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            except Exception:
                pass
    time.sleep(0.8)

def main():
    print("========================================================")
    print("       AreneSha AI Labs - Lyra Vision Platform          ")
    print(f"       OS: {sys.platform} | Python: {sys.version.split()[0]}")
    print("========================================================")
    print()

    free_port(8000)

    app_py = BACKEND_DIR / "app.py"
    if not app_py.exists():
        print(f"[ERROR] Could not find backend entry point at {app_py}")
        sys.exit(1)

    print("Starting Lyra Engine on http://127.0.0.1:8000 ...")
    try:
        os.chdir(str(BACKEND_DIR))
        # Replace current process or run subprocess
        if hasattr(os, "execv"):
            os.execv(sys.executable, [sys.executable, "app.py"])
        else:
            subprocess.run([sys.executable, "app.py"])
    except KeyboardInterrupt:
        print("\nLyra Engine stopped.")

if __name__ == "__main__":
    main()

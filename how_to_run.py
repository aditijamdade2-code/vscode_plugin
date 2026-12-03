#!/usr/bin/env python3
"""
========================================================================
       ARENESHA AI LABS — LYRA AI VISION & TRAINING PLATFORM
       Universal "How To Run" All-in-One Master Script
       Compatible with Windows, macOS, and Linux
========================================================================

Usage:
    python how_to_run.py   (or: python3 how_to_run.py)
    OR double-click: how_to_run.bat (Windows)
    OR execute:      ./how_to_run.sh (macOS & Linux)
"""

import os
import sys
import time
import socket
import shutil
import platform
import subprocess
import webbrowser
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent
BACKEND_DIR = ROOT_DIR / "backend"
EXTENSION_DIR = ROOT_DIR / "extension"

def clear_screen():
    try:
        os.system('cls' if os.name == 'nt' else 'clear')
    except Exception:
        pass

def print_header():
    os_name = platform.system()
    arch = platform.machine()
    py_ver = f"{sys.version_info.major}.{sys.version_info.minor}.{sys.version_info.micro}"
    print("========================================================================")
    print("        ARENESHA AI LABS — LYRA AI VISION PLATFORM                     ")
    print(f"        Operating System: {os_name} ({arch}) | Python {py_ver}")
    print("========================================================================")
    print()

def free_port(port: int = 8000):
    """Release port 8000 cross-platform on Windows, macOS, and Linux."""
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        if s.connect_ex(("127.0.0.1", port)) != 0:
            return  # Port is already free

    print(f"[*] Port {port} is currently in use. Cleaning up previous instance...")
    if sys.platform == "win32":
        subprocess.run(
            f'for /f "tokens=5" %a in (\'netstat -aon ^| findstr :{port} ^| findstr LISTENING\') do taskkill /F /PID %a',
            shell=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL
        )
    else:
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
    print(f"  ✓ Port {port} is now free.")

def check_and_install_dependencies():
    """Verify required Python packages are installed, offering 1-click install if missing."""
    required = ["flask", "torch", "ultralytics", "cv2", "psutil"]
    missing = []
    for pkg in required:
        try:
            if pkg == "cv2":
                __import__("cv2")
            else:
                __import__(pkg)
        except ImportError:
            missing.append(pkg)

    if not missing:
        print("✓ All required Python packages are installed.")
        return True

    print(f"[!] Missing required Python packages: {', '.join(missing)}")
    choice = input("Would you like to install them now automatically? [Y/n]: ").strip().lower()
    if choice in ["", "y", "yes"]:
        print("\nInstalling dependencies...")
        req_file = BACKEND_DIR / "requirements.txt"
        if sys.platform == "darwin" and (BACKEND_DIR / "requirements-macos.txt").exists():
            req_file = BACKEND_DIR / "requirements-macos.txt"
        elif shutil.which("nvidia-smi") and (BACKEND_DIR / "requirements-gpu.txt").exists():
            print("  -> Detected NVIDIA GPU hardware! Installing PyTorch with CUDA acceleration...")
            req_file = BACKEND_DIR / "requirements-gpu.txt"
        elif sys.platform.startswith("linux") and (BACKEND_DIR / "requirements-linux.txt").exists():
            req_file = BACKEND_DIR / "requirements-linux.txt"

        cmd = [sys.executable, "-m", "pip", "install", "-r", str(req_file)]
        res = subprocess.run(cmd)
        if res.returncode == 0:
            print("\n✓ Dependencies installed successfully!\n")
            return True
        else:
            print(f"\n[!] pip install exited with code {res.returncode}. Continuing anyway...")
            return False
    return True

def install_vscode_plugin():
    """Install the pre-built VSIX plugin into Visual Studio Code."""
    print("\n--------------------------------------------------------")
    print("Installing Lyra AI Extension into VS Code...")
    print("--------------------------------------------------------")
    code_bin = shutil.which("code")
    if not code_bin and sys.platform == "darwin":
        cand = Path("/Applications/Visual Studio Code.app/Contents/Resources/app/bin/code")
        if cand.exists():
            code_bin = str(cand)

    vsix_files = [
        ROOT_DIR / "lyra-ai-1.5.4.vsix",
        EXTENSION_DIR / "lyra-ai-1.5.4.vsix",
        ROOT_DIR / "lyra-ai-1.5.3.vsix",
        EXTENSION_DIR / "lyra-ai-1.5.3.vsix",
        ROOT_DIR / "lyra-ai-1.5.2.vsix",
        EXTENSION_DIR / "lyra-ai-1.5.2.vsix",
        ROOT_DIR / "lyra-ai-1.5.1.vsix",
        EXTENSION_DIR / "lyra-ai-1.5.1.vsix",
        ROOT_DIR / "lyra-ai-1.4.9.vsix",
        EXTENSION_DIR / "lyra-ai-1.4.9.vsix",
        ROOT_DIR / "lyra-ai-1.4.8.vsix",
        EXTENSION_DIR / "lyra-ai-1.4.8.vsix",
        ROOT_DIR / "lyra-ai-1.4.7.vsix",
        EXTENSION_DIR / "lyra-ai-1.4.7.vsix",
        ROOT_DIR / "lyra-ai-1.1.0.vsix",
        ROOT_DIR / "lyra-ai-1.0.0.vsix",
        EXTENSION_DIR / "lyra-ai-1.1.0.vsix"
    ]
    target_vsix = next((f for f in vsix_files if f.exists()), None)
    if not target_vsix:
        for pattern in ["lyra-ai-*.vsix", "extension/lyra-ai-*.vsix"]:
            matches = list(ROOT_DIR.glob(pattern))
            if matches:
                target_vsix = matches[0]
                break

    if not target_vsix:
        print("[!] No .vsix package found. Run 'build_and_package' first.")
        input("Press Enter to continue...")
        return

    if not code_bin:
        print("[!] 'code' CLI was not found in PATH.")
        print(f"    Manual install: In VS Code, go to Extensions (Ctrl+Shift+X) -> ... -> Install from VSIX -> choose:\n    {target_vsix}")
        input("Press Enter to continue...")
        return

    res = subprocess.run([code_bin, "--install-extension", str(target_vsix), "--force"])
    if res.returncode == 0:
        print(f"\n✓ Successfully installed {target_vsix.name} into VS Code!")
        print("  Reload VS Code (Ctrl+Shift+P / Cmd+Shift+P -> 'Developer: Reload Window') to activate.")
    else:
        print(f"\n[!] Failed to install extension automatically (code {res.returncode}).")
    input("\nPress Enter to return to menu...")

def run_self_test():
    """Execute test_backend.py test suite."""
    print("\n--------------------------------------------------------")
    print("Running Backend Self-Test Suite...")
    print("--------------------------------------------------------")
    test_script = BACKEND_DIR / "test_backend.py"
    if not test_script.exists():
        print(f"[!] Test script not found at {test_script}")
        input("Press Enter to continue...")
        return
    subprocess.run([sys.executable, str(test_script)], cwd=str(BACKEND_DIR))
    input("\nPress Enter to return to menu...")

def run_share_tunnel():
    """Launch public HTTPS share tunnel."""
    print("\n--------------------------------------------------------")
    print("Launching Shareable Tunnel Generator...")
    print("--------------------------------------------------------")
    tunnel_script = ROOT_DIR / "share_tunnel.py"
    if not tunnel_script.exists():
        print(f"[!] share_tunnel.py not found at {tunnel_script}")
        input("Press Enter to continue...")
        return
    subprocess.run([sys.executable, str(tunnel_script)], cwd=str(ROOT_DIR))

def start_engine_and_browser():
    """Start the Lyra backend engine and auto-open the browser."""
    free_port(8000)

    app_py = BACKEND_DIR / "app.py"
    if not app_py.exists():
        print(f"[ERROR] Could not find backend entry point at {app_py}")
        sys.exit(1)

    print()
    print("========================================================================")
    print("  🚀 STARTING LYRA CPU ENGINE ON http://127.0.0.1:8000")
    print("========================================================================")
    print("  • Web Studio:       http://127.0.0.1:8000")
    print("  • Inside VS Code:   Click '⚡ Lyra: CPU Studio' in status bar")
    print("                      OR run 'Simple Browser: Show' -> http://127.0.0.1:8000")
    print("  • Press CTRL+C in this terminal window to stop the server.")
    print("========================================================================")
    print()

    def _open():
        time.sleep(1.2)
        try:
            webbrowser.open("http://127.0.0.1:8000")
        except Exception:
            pass

    import threading
    threading.Thread(target=_open, daemon=True).start()

    os.chdir(str(BACKEND_DIR))
    try:
        if hasattr(os, "execv"):
            os.execv(sys.executable, [sys.executable, "app.py"])
        else:
            subprocess.run([sys.executable, "app.py"])
    except KeyboardInterrupt:
        print("\n\n[✓] Lyra Engine safely stopped.")

def main_menu():
    clear_screen()
    print_header()
    check_and_install_dependencies()

    print()
    print("What would you like to do?")
    print("  [1] 🚀 Start Lyra Vision & Training Engine (Default: opens in browser & VS Code)")
    print("  [2] 🔌 Install Lyra Extension into Visual Studio Code")
    print("  [3] 🌐 Generate Live Shareable Link (Zero-Plugin Tunnel to send to others)")
    print("  [4] 🧪 Run Backend Verification Tests")
    print("  [5] 📦 Package Complete Project into .ZIP Archive")
    print("  [q] Quit")
    print()

    try:
        choice = input("Enter choice [1-5] (Default is 1): ").strip().lower()
    except (KeyboardInterrupt, EOFError):
        print("\nExiting...")
        return

    if choice in ["", "1"]:
        start_engine_and_browser()
    elif choice == "2":
        install_vscode_plugin()
        main_menu()
    elif choice == "3":
        run_share_tunnel()
    elif choice == "4":
        run_self_test()
        main_menu()
    elif choice == "5":
        pkg_script = ROOT_DIR / "package_project.py"
        subprocess.run([sys.executable, str(pkg_script)])
        input("\nPress Enter to return to menu...")
        main_menu()
    elif choice in ["q", "quit", "exit"]:
        print("Goodbye!")
        sys.exit(0)
    else:
        print("Invalid choice.")
        time.sleep(1)
        main_menu()

if __name__ == "__main__":
    try:
        main_menu()
    except KeyboardInterrupt:
        print("\nGoodbye!")

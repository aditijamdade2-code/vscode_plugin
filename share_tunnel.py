import os
import sys
import time
import socket
import subprocess
import urllib.request
import re

def is_port_in_use(port: int = 8000) -> bool:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        return s.connect_ex(('127.0.0.1', port)) == 0

def get_public_ip() -> str:
    try:
        return urllib.request.urlopen('https://api.ipify.org', timeout=3).read().decode('utf-8')
    except Exception:
        return "127.0.0.1"

def main():
    print("========================================================")
    print("      Lyra AI Platform — Shareable Link Generator       ")
    print("========================================================")
    print()

    # Step 1: Ensure Backend is Running
    if not is_port_in_use(8000):
        print("[1/3] Backend server is not running. Launching it now...")
        backend_dir = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'backend')
        subprocess.Popen(
            [sys.executable, "app.py"],
            cwd=backend_dir,
            creationflags=subprocess.CREATE_NEW_CONSOLE if os.name == 'nt' else 0
        )
        # Wait for port to become active
        for _ in range(15):
            time.sleep(1)
            if is_port_in_use(8000):
                break
        print("  ✓ Backend running on http://127.0.0.1:8000")
    else:
        print("[1/3] Backend server is already running on http://127.0.0.1:8000")

    # Step 2: Get Public IP (used for Localtunnel friendly password)
    public_ip = get_public_ip()

    # Step 3: Launch LocalTunnel to generate Public HTTPS Link
    print("[2/3] Generating secure public HTTPS tunnel...")
    import shutil
    if not shutil.which("npx"):
        print("\n[!] Node.js / npx was not found in your PATH.")
        if sys.platform == "darwin":
            print("    Please install Node.js via Homebrew: brew install node")
        elif sys.platform.startswith("linux"):
            print("    Please install Node.js: sudo apt install nodejs npm (or equivalent)")
        else:
            print("    Please install Node.js from https://nodejs.org/")
        return

    proc = subprocess.Popen(
        ["npx", "-y", "localtunnel", "--port", "8000"],
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
        bufsize=1
    )

    tunnel_url = None
    for line in proc.stdout:
        print(line, end="")
        if "your url is:" in line.lower():
            match = re.search(r'https://[^\s]+', line)
            if match:
                tunnel_url = match.group(0)
                break

    if not tunnel_url:
        print("\n[!] Could not parse tunnel URL automatically.")
        print("    If localtunnel is still running, check above output for your URL.")
        return

    # Try copying to system clipboard (Windows: clip, macOS: pbcopy, Linux: wl-copy/xclip)
    copied_text = ""
    try:
        import subprocess as sp
        if sys.platform == 'win32':
            sp.run(['clip'], input=tunnel_url.strip().encode('utf-8'), check=False)
            copied_text = " (Copied to Clipboard!)"
        elif sys.platform == 'darwin':
            sp.run(['pbcopy'], input=tunnel_url.strip().encode('utf-8'), check=False)
            copied_text = " (Copied to Clipboard!)"
        else:
            if shutil.which('wl-copy'):
                sp.run(['wl-copy'], input=tunnel_url.strip().encode('utf-8'), check=False)
                copied_text = " (Copied to Clipboard!)"
            elif shutil.which('xclip'):
                sp.run(['xclip', '-selection', 'clipboard'], input=tunnel_url.strip().encode('utf-8'), check=False)
                copied_text = " (Copied to Clipboard!)"
            elif shutil.which('xsel'):
                sp.run(['xsel', '--clipboard', '--input'], input=tunnel_url.strip().encode('utf-8'), check=False)
                copied_text = " (Copied to Clipboard!)"
    except Exception:
        copied_text = ""

    print()
    print("========================================================")
    print(f"  SHAREABLE PUBLIC LINK: {tunnel_url}{copied_text}")
    print("========================================================")
    print()
    print("SEND THIS MESSAGE TO THE OTHER PERSON:")
    print("--------------------------------------------------------")
    print(f"Hi! Here is the live link to Lyra AI Platform:")
    print(f"URL: {tunnel_url}")
    print()
    print("How to open it directly inside your VS Code (No Plugin Needed):")
    print("1. In VS Code, press: Ctrl + Shift + P")
    print("2. Type: Simple Browser: Show")
    print(f"3. Paste this link: {tunnel_url}")
    print(f"(If prompted for a password/IP by localtunnel, enter: {public_ip})")
    print("--------------------------------------------------------")
    print()
    print("Keep this terminal window OPEN while they use it.")
    print("Press CTRL+C to stop sharing.")

    try:
        proc.wait()
    except KeyboardInterrupt:
        print("\nStopping share tunnel...")
        proc.terminate()

if __name__ == '__main__':
    main()

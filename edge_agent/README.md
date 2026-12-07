# Lyra Edge Board Agent (NVIDIA Jetson Orin Nano)

Run this lightweight agent on the physical Jetson Orin Nano connected to your laptop (via USB-C `192.168.55.1` or Wi-Fi/LAN) to deploy models and run on-board inference from VS Code.

## Quick Setup on Jetson Orin Nano

```bash
pip3 install flask flask-cors ultralytics opencv-python numpy
python3 jetson_agent.py
```

By default it listens on `0.0.0.0:8090`.
- **USB-C Direct Connection**: Plug USB-C from Jetson Orin Nano into your laptop -> connect in VS Code using `192.168.55.1` port `8090`.
- **LAN / Wi-Fi Connection**: Run `hostname -I` on the Jetson and enter that IP in VS Code.


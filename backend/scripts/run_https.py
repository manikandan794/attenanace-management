#!/usr/bin/env python3
"""
Runs the backend over HTTPS, bound to all interfaces (0.0.0.0) so both
127.0.0.1/localhost AND devices on the same LAN/hotspot can reach it -
required because browsers restrict camera access (getUserMedia) on
insecure HTTP origins other than localhost (section 2).

Usage:
    python scripts/run_https.py [--port 8443]

Requires certs/dev-cert.pem and certs/dev-key.pem - run
scripts/generate_dev_cert.py first if they don't exist yet.
"""
import argparse
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from app.utils.network import detect_lan_ip  # noqa: E402

CERT_PATH = os.path.join(os.path.dirname(__file__), "..", "certs", "dev-cert.pem")
KEY_PATH = os.path.join(os.path.dirname(__file__), "..", "certs", "dev-key.pem")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--port", type=int, default=8001, help="Port to listen on (default: 8001 to match API client)")
    parser.add_argument("--host", default="0.0.0.0", help="Bind address - 0.0.0.0 exposes to the LAN")
    args = parser.parse_args()

    if not (os.path.exists(CERT_PATH) and os.path.exists(KEY_PATH)):
        print("No dev certificate found. Generating one now...")
        import subprocess
        subprocess.run([sys.executable, os.path.join(os.path.dirname(__file__), "generate_dev_cert.py")], check=True)

    lan_ip = detect_lan_ip()

    print("=" * 60)
    print("HOSTEL MANAGEMENT SYSTEM - BACKEND STARTING (HTTPS)")
    print("=" * 60)
    print(f"Local:  https://127.0.0.1:{args.port}")
    print(f"LAN:    https://{lan_ip}:{args.port}")
    print(f"API docs: https://127.0.0.1:{args.port}/api/docs")
    print("-" * 60)
    print("Devices on the same Wi-Fi/hotspot can open the LAN URL above.")
    print("The browser will warn about the self-signed certificate on")
    print("first visit - see README.md 'HTTPS LAN access' to trust it.")
    print("=" * 60)

    import uvicorn
    uvicorn.run(
        "app.main:app",
        host=args.host,
        port=args.port,
        ssl_certfile=CERT_PATH,
        ssl_keyfile=KEY_PATH,
        reload=False,
    )


if __name__ == "__main__":
    main()

import socket


def detect_lan_ip() -> str:
    """Best-effort LAN IP detection (see scripts/generate_dev_cert.py for
    the detailed explanation). Falls back to 127.0.0.1 if there is no
    network route at all."""
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        s.connect(("8.8.8.8", 80))
        return s.getsockname()[0]
    except OSError:
        return "127.0.0.1"
    finally:
        s.close()

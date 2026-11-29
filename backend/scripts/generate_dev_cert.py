#!/usr/bin/env python3
"""
Generates a self-signed TLS certificate for local/LAN HTTPS development
(master prompt update, section 2). NOT for production - see the
TrueNAS/reverse-proxy section of the README for real HTTPS termination.

The certificate's Subject Alternative Names include localhost, 127.0.0.1,
and the machine's actual LAN IP (auto-detected), so a phone on the same
Wi-Fi/hotspot can open https://<LAN-IP>:PORT without a hostname mismatch
error - only the "self-signed, not from a trusted CA" warning remains,
which is expected and documented in the README.

Usage:
    python scripts/generate_dev_cert.py
Writes certs/dev-cert.pem and certs/dev-key.pem.
"""
import ipaddress
import os
import sys
from datetime import datetime, timedelta, timezone

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from app.utils.network import detect_lan_ip  # noqa: E402

CERT_DIR = os.path.join(os.path.dirname(__file__), "..", "certs")
CERT_PATH = os.path.join(CERT_DIR, "dev-cert.pem")
KEY_PATH = os.path.join(CERT_DIR, "dev-key.pem")


def main():
    try:
        from cryptography import x509
        from cryptography.hazmat.primitives import hashes, serialization
        from cryptography.hazmat.primitives.asymmetric import rsa
        from cryptography.x509.oid import NameOID
    except ImportError:
        print("The 'cryptography' package is required: pip install cryptography")
        sys.exit(1)

    os.makedirs(CERT_DIR, exist_ok=True)
    lan_ip = detect_lan_ip()

    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)

    subject = issuer = x509.Name([
        x509.NameAttribute(NameOID.COMMON_NAME, "Hostel Management System (dev)"),
    ])

    san_entries = [
        x509.DNSName("localhost"),
        x509.DNSName("hostel.local"),
        x509.IPAddress(ipaddress.ip_address("127.0.0.1")),
    ]
    try:
        san_entries.append(x509.IPAddress(ipaddress.ip_address(lan_ip)))
    except ValueError:
        pass

    cert = (
        x509.CertificateBuilder()
        .subject_name(subject)
        .issuer_name(issuer)
        .public_key(key.public_key())
        .serial_number(x509.random_serial_number())
        .not_valid_before(datetime.now(timezone.utc) - timedelta(days=1))
        .not_valid_after(datetime.now(timezone.utc) + timedelta(days=825))  # ~ browser max
        .add_extension(x509.SubjectAlternativeName(san_entries), critical=False)
        .add_extension(x509.BasicConstraints(ca=True, path_length=None), critical=True)
        .sign(key, hashes.SHA256())
    )

    with open(KEY_PATH, "wb") as f:
        f.write(key.private_bytes(
            encoding=serialization.Encoding.PEM,
            format=serialization.PrivateFormat.TraditionalOpenSSL,
            encryption_algorithm=serialization.NoEncryption(),
        ))
    with open(CERT_PATH, "wb") as f:
        f.write(cert.public_bytes(serialization.Encoding.PEM))

    print(f"Certificate written to {CERT_PATH}")
    print(f"Key written to {KEY_PATH}")
    print(f"Detected LAN IP: {lan_ip}")
    print("Covers: localhost, hostel.local, 127.0.0.1, and the LAN IP above.")
    print("\nThis is a self-signed certificate for local/LAN development only.")
    print("Browsers will show a trust warning until you install/trust it locally -")
    print("see README.md 'HTTPS LAN access' for exact steps per OS/device.")


if __name__ == "__main__":
    main()

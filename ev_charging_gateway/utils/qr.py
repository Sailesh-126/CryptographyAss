"""
QR Code simulation module.
Since qrcode library may not be installed, we store the QR payload
as a base64-encoded string and display a terminal-friendly representation.

In a real deployment this would generate an actual QR image.
"""

import base64
import json


def generate_qr_payload(nonce_hex: str, ct_hex: str) -> str:
    """
    Pack nonce + ciphertext into a base64 string representing QR content.
    In a real kiosk this would be rendered as an image QR code.
    """
    payload = json.dumps({"nonce": nonce_hex, "ct": ct_hex})
    return base64.urlsafe_b64encode(payload.encode()).decode()


def parse_qr_payload(qr_string: str) -> dict:
    """Decode QR payload back to {'nonce': ..., 'ct': ...}."""
    decoded = base64.urlsafe_b64decode(qr_string.encode()).decode()
    return json.loads(decoded)


def display_qr(qr_string: str, title: str = "QR CODE"):
    """Print a simple ASCII border to represent a QR code on a terminal kiosk."""
    width = 56
    border = "█" * width
    print(f"\n{border}")
    print(f"  ▌ {title:^{width-6}} ▐")
    print(f"  ▌ {'(Scan with EV Owner Device)':^{width-6}} ▐")
    print(f"  ▌")
    # Print payload in chunks
    chunk_size = width - 6
    for i in range(0, len(qr_string), chunk_size):
        chunk = qr_string[i:i+chunk_size]
        print(f"  ▌ {chunk:<{chunk_size}} ▐")
    print(f"  ▌")
    print(f"{border}\n")


def save_qr_to_file(qr_string: str, filepath: str):
    """Save the QR payload string to a file (simulating a QR image file)."""
    with open(filepath, 'w') as f:
        f.write(qr_string)


def load_qr_from_file(filepath: str) -> str:
    """Load QR payload from file."""
    with open(filepath) as f:
        return f.read().strip()

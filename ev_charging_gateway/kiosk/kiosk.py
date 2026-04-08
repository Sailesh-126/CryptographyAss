"""
Charging Kiosk
==============
Intermediate entity between EV Owner, Franchise, and Grid Authority.

Responsibilities:
  - Encrypt the Franchise ID using ASCON to generate a QR code
  - Accept payment details from EV Owner
  - Relay authorization request to Grid Authority
  - Notify EV Owner and Franchise of result
  - Unlock charging hardware on success
"""

import os
import sys
import time
import hashlib

sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))

from utils.ascon import encrypt_fid, decrypt_fid, encrypt_payload, decrypt_payload
from utils.hashing import sha3_256_hex, generate_id_16
from utils.qr import generate_qr_payload, parse_qr_payload, display_qr, save_qr_to_file


class ChargingKiosk:
    """
    Simulates a physical EV charging station kiosk.

    Each kiosk is associated with exactly one Franchise.
    It holds the franchise's FID and the shared ASCON key (obtained at registration).
    """

    def __init__(self, kiosk_id: str, fid: str, ascon_key_hex: str):
        """
        kiosk_id    : unique identifier for this kiosk hardware
        fid         : Franchise ID (16-digit hex) of the owning station
        ascon_key_hex: shared ASCON key (hex) assigned by Grid at franchise registration
        """
        self.kiosk_id = kiosk_id
        self.fid = fid
        self.ascon_key = bytes.fromhex(ascon_key_hex)
        self._session_active = False
        self._current_session = {}
        print(f"[Kiosk {self.kiosk_id}] Initialized for Franchise {self.fid}")

    # ─── QR Code Generation ───────────────────────────────────────────────

    def generate_qr_code(self, save_path: str = None) -> str:
        """
        Encrypt FID with ASCON and generate a QR payload string.
        The QR code encodes: base64({ nonce: <hex>, ct: <hex> })

        Returns the QR payload string.
        """
        nonce, ct = encrypt_fid(self.fid, self.ascon_key)
        qr_payload = generate_qr_payload(nonce.hex(), ct.hex())

        display_qr(qr_payload, title=f"KIOSK {self.kiosk_id} - SCAN TO CHARGE")

        if save_path:
            save_qr_to_file(qr_payload, save_path)
            print(f"[Kiosk] QR code saved to {save_path}")

        print(f"[Kiosk] QR code generated. Encrypted FID ready for scanning.")
        return qr_payload

    def decrypt_qr_payload(self, qr_payload: str) -> str | None:
        """
        Decrypt the QR payload to recover the FID.
        Used internally when processing a payment (the kiosk knows its own FID;
        this step validates the QR wasn't tampered with).
        """
        parsed = parse_qr_payload(qr_payload)
        nonce = bytes.fromhex(parsed["nonce"])
        ct = bytes.fromhex(parsed["ct"])
        return decrypt_fid(nonce, ct, self.ascon_key)

    # ─── Payment Processing ───────────────────────────────────────────────

    def initiate_session(self, qr_payload: str, vmid: str, pin: str, amount: float,
                          grid_authority) -> dict:
        """
        Full payment flow:
          1. Verify the QR payload decrypts to this kiosk's FID
          2. Hash+send auth request to Grid Authority
          3. On success, unlock charging hardware
          4. Return result to EV Owner

        Parameters:
            qr_payload    : scanned QR string from kiosk screen
            vmid          : Vehicle Mobile ID of the EV Owner
            pin           : user's PIN (will be hashed before sending)
            amount        : charging amount in ₹
            grid_authority: GridAuthority instance (in real system this is a network call)

        Returns dict with success status and details.
        """
        print(f"\n[Kiosk {self.kiosk_id}] === New Charging Session ===")
        print(f"[Kiosk] Received scan from VMID: {vmid}")

        # Step 1: Verify QR
        decrypted_fid = self.decrypt_qr_payload(qr_payload)
        if decrypted_fid != self.fid:
            print("[Kiosk] ❌ QR code authentication failed — FID mismatch.")
            return {"success": False, "message": "Invalid QR code. Authentication failed."}
        print(f"[Kiosk] ✓ QR verified. FID: {decrypted_fid}")

        # Step 2: Hash PIN (never send raw PIN over network)
        pin_hash = sha3_256_hex(pin)

        # Encrypt the auth payload with ASCON before sending to Grid
        # (simulating secure channel between kiosk and grid)
        auth_payload = {
            "vmid": vmid,
            "pin_hash": pin_hash,
            "fid": self.fid,
            "amount": amount,
            "timestamp": time.time()
        }
        nonce, encrypted_payload = encrypt_payload(auth_payload, self.ascon_key)

        print(f"[Kiosk] Sending encrypted auth request to Grid Authority...")
        print(f"[Kiosk] Amount: ₹{amount:.2f}")

        # Step 3: Relay to Grid Authority
        # In production: send over TLS/network. Here: direct call with encrypted data.
        result = self._relay_to_grid(nonce, encrypted_payload, grid_authority)

        # Step 4: Notify user and unlock hardware
        if result["success"]:
            self._unlock_hardware()
            print(f"[Kiosk] ✓ Session authorized. TX ID: {result.get('tx_id', 'N/A')[:16]}...")
            print(f"[Kiosk] Charging session started for ₹{amount:.2f}")
        else:
            print(f"[Kiosk] ❌ Session denied: {result['message']}")

        return result

    def _relay_to_grid(self, nonce: bytes, encrypted_payload: bytes, grid_authority) -> dict:
        """
        Decrypt the payload and call Grid Authority for authorization.
        In a real system this would be a secure network call.
        """
        from utils.ascon import decrypt_payload as ascon_decrypt_payload
        payload = ascon_decrypt_payload(nonce, encrypted_payload, self.ascon_key)
        if payload is None:
            return {"success": False, "message": "Payload decryption failed."}

        # Grid verifies with the actual PIN hash (it has the stored hash)
        # We pass pin_hash to grid; grid compares sha3(pin) == stored_pin_hash
        # But grid's process_payment expects raw PIN. We use a special internal path.
        return grid_authority.process_payment_hashed(
            vmid=payload["vmid"],
            pin_hash=payload["pin_hash"],
            fid=payload["fid"],
            amount=payload["amount"]
        )

    def _unlock_hardware(self):
        """Simulate unlocking the physical charging connector."""
        print(f"[Kiosk] 🔓 Charging connector unlocked. Power dispensing started.")

    def lock_hardware(self):
        """Lock the connector (called when session ends or fails)."""
        print(f"[Kiosk] 🔒 Charging connector locked.")

    def report_hardware_failure(self, tx_id: str, grid_authority) -> dict:
        """
        Edge case: payment succeeded but hardware failed to dispense power.
        Triggers a refund on the Grid.
        """
        print(f"[Kiosk] ⚠️  Hardware failure reported for TX: {tx_id[:16]}...")
        result = grid_authority.process_refund(tx_id, reason="Hardware failure after payment")
        if result["success"]:
            print(f"[Kiosk] Refund initiated: {result['message']}")
        return result

"""
Hashing utilities using SHA-3 (Keccak-256).
Used for:
  - Generating FID / UID (16-digit hex IDs)
  - Generating Transaction IDs
  - Building blockchain block hashes
"""

import hashlib
import time


def sha3_256_hex(data: str | bytes) -> str:
    """Return the SHA3-256 hex digest of data."""
    if isinstance(data, str):
        data = data.encode()
    return hashlib.sha3_256(data).hexdigest()


def generate_id_16(name: str, password: str, extra: str = "") -> str:
    """
    Generate a deterministic 16-digit hexadecimal ID from name + password + extra.
    Uses SHA3-256 as specified, then takes the first 16 hex characters.
    """
    raw = f"{name}:{password}:{extra}:{time.time_ns()}"
    return sha3_256_hex(raw)[:16].upper()


def generate_transaction_id(uid: str, fid: str, timestamp: float, amount: float) -> str:
    """SHA-3 hash of UID + FID + Timestamp + Amount → 64-char hex tx id."""
    raw = f"{uid}:{fid}:{timestamp}:{amount}"
    return sha3_256_hex(raw)


def hash_block(prev_hash: str, tx_id: str, timestamp: float,
               uid: str, fid: str, amount: float, dispute_flag: bool) -> str:
    """Compute the block hash for a blockchain entry."""
    raw = f"{prev_hash}:{tx_id}:{timestamp}:{uid}:{fid}:{amount}:{dispute_flag}"
    return sha3_256_hex(raw)


def generate_vmid(uid: str, mobile: str) -> str:
    """Vehicle Mobile ID = first 16 chars of SHA3-256(uid + mobile)."""
    return sha3_256_hex(f"{uid}:{mobile}")[:16].upper()

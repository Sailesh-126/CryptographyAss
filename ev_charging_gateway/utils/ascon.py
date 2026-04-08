"""
ASCON-128 Lightweight Authenticated Encryption
Reference: https://ascon.iaik.tugraz.at/
ASCON is the NIST-selected lightweight cryptography standard for IoT/embedded systems.

This is a pure-Python implementation of ASCON-128.
"""

def _rotr(x, n, w=64):
    return ((x >> n) | (x << (w - n))) & ((1 << w) - 1)


def _ascon_substitution(S):
    """5-bit S-box applied bitsliced across 64 bits."""
    S[0] ^= S[4]; S[4] ^= S[3]; S[2] ^= S[1]
    T = [(S[i] ^ 0xFFFFFFFFFFFFFFFF) & S[(i+1)%5] for i in range(5)]
    for i in range(5): S[i] ^= T[(i+1)%5]
    S[1] ^= S[0]; S[0] ^= S[4]; S[3] ^= S[2]; S[2] ^= 0xFFFFFFFFFFFFFFFF
    return S


def _ascon_linear(S):
    S[0] ^= _rotr(S[0], 19) ^ _rotr(S[0], 28)
    S[1] ^= _rotr(S[1], 61) ^ _rotr(S[1], 39)
    S[2] ^= _rotr(S[2],  1) ^ _rotr(S[2],  6)
    S[3] ^= _rotr(S[3], 10) ^ _rotr(S[3], 17)
    S[4] ^= _rotr(S[4],  7) ^ _rotr(S[4], 41)
    return S


def _ascon_permutation(S, rounds):
    ROUND_CONSTANTS = [
        0xf0, 0xe1, 0xd2, 0xc3, 0xb4, 0xa5, 0x96, 0x87, 0x78, 0x69, 0x5a, 0x4b
    ]
    start = 12 - rounds
    for i in range(start, 12):
        S[2] ^= ROUND_CONSTANTS[i]
        S = _ascon_substitution(S)
        S = _ascon_linear(S)
    return S


def _bytes_to_state(b):
    """Convert 40 bytes to list of 5 x 64-bit words."""
    return [int.from_bytes(b[8*i:8*(i+1)], 'big') for i in range(5)]


def _state_to_bytes(S):
    return b''.join(w.to_bytes(8, 'big') for w in S)


def _pad(data: bytes) -> bytes:
    """ASCON padding: append 0x80 followed by zeros to reach next 8-byte boundary."""
    return data + b'\x80' + b'\x00' * (7 - len(data) % 8)


def ascon_encrypt(key: bytes, nonce: bytes, associated_data: bytes, plaintext: bytes) -> bytes:
    """
    ASCON-128 authenticated encryption.
    key: 16 bytes, nonce: 16 bytes
    Returns ciphertext (same length as plaintext) + 16-byte tag.
    """
    assert len(key) == 16 and len(nonce) == 16

    # Initialization
    IV = (0x80400c0600000000).to_bytes(8, 'big')
    S = _bytes_to_state(IV + key + nonce)
    S = _ascon_permutation(S, 12)
    S[3] ^= int.from_bytes(key[:8], 'big')
    S[4] ^= int.from_bytes(key[8:], 'big')

    # Associated data
    if associated_data:
        padded_ad = _pad(associated_data)
        for i in range(0, len(padded_ad), 8):
            S[0] ^= int.from_bytes(padded_ad[i:i+8], 'big')
            S = _ascon_permutation(S, 6)
    S[4] ^= 1

    # Encrypt: process full 8-byte blocks
    ciphertext = b''
    pt_len = len(plaintext)
    # Full blocks
    offset = 0
    while offset + 8 <= pt_len:
        S[0] ^= int.from_bytes(plaintext[offset:offset+8], 'big')
        ciphertext += S[0].to_bytes(8, 'big')
        S = _ascon_permutation(S, 6)
        offset += 8
    # Final partial block (always executed — may be 0 plaintext bytes but always pads)
    remaining = pt_len - offset           # 0..7 bytes of real plaintext remain
    last_pt = plaintext[offset:]          # 0..7 bytes
    padded_last = _pad(last_pt)           # always exactly 8 bytes
    S[0] ^= int.from_bytes(padded_last, 'big')
    ciphertext += S[0].to_bytes(8, 'big')[:remaining]   # output only real bytes

    # Finalization
    S[1] ^= int.from_bytes(key[:8], 'big')
    S[2] ^= int.from_bytes(key[8:], 'big')
    S = _ascon_permutation(S, 12)
    S[3] ^= int.from_bytes(key[:8], 'big')
    S[4] ^= int.from_bytes(key[8:], 'big')
    tag = S[3].to_bytes(8, 'big') + S[4].to_bytes(8, 'big')

    return ciphertext + tag


def ascon_decrypt(key: bytes, nonce: bytes, associated_data: bytes, ciphertext_with_tag: bytes):
    """
    ASCON-128 authenticated decryption.
    Returns plaintext bytes, or None if tag verification fails.
    """
    assert len(key) == 16 and len(nonce) == 16
    if len(ciphertext_with_tag) < 16:
        return None

    ciphertext = ciphertext_with_tag[:-16]
    tag        = ciphertext_with_tag[-16:]
    ct_len     = len(ciphertext)

    # Initialization
    IV = (0x80400c0600000000).to_bytes(8, 'big')
    S = _bytes_to_state(IV + key + nonce)
    S = _ascon_permutation(S, 12)
    S[3] ^= int.from_bytes(key[:8], 'big')
    S[4] ^= int.from_bytes(key[8:], 'big')

    # Associated data
    if associated_data:
        padded_ad = _pad(associated_data)
        for i in range(0, len(padded_ad), 8):
            S[0] ^= int.from_bytes(padded_ad[i:i+8], 'big')
            S = _ascon_permutation(S, 6)
    S[4] ^= 1

    # Decrypt: full 8-byte blocks
    plaintext = b''
    offset = 0
    while offset + 8 <= ct_len:
        c_word = int.from_bytes(ciphertext[offset:offset+8], 'big')
        plaintext += (S[0] ^ c_word).to_bytes(8, 'big')
        S[0] = c_word
        S = _ascon_permutation(S, 6)
        offset += 8

    # Final partial block
    remaining = ct_len - offset           # 0..7
    last_ct   = ciphertext[offset:]       # 0..7 bytes of ciphertext
    # Pad the ciphertext fragment with zeros to 8 bytes for XOR
    c_word = int.from_bytes(last_ct + b'\x00' * (8 - remaining), 'big')
    p_word = S[0] ^ c_word
    last_pt = p_word.to_bytes(8, 'big')[:remaining]
    plaintext += last_pt
    # Reconstruct state: replace the state with (plaintext_fragment || 0x80 || 0x00s) XOR'd in
    padded_last_pt = _pad(last_pt)        # = last_pt + 0x80 + 0x00*(7-remaining)
    S[0] ^= int.from_bytes(padded_last_pt, 'big')

    # Finalization
    S[1] ^= int.from_bytes(key[:8], 'big')
    S[2] ^= int.from_bytes(key[8:], 'big')
    S = _ascon_permutation(S, 12)
    S[3] ^= int.from_bytes(key[:8], 'big')
    S[4] ^= int.from_bytes(key[8:], 'big')
    expected_tag = S[3].to_bytes(8, 'big') + S[4].to_bytes(8, 'big')

    if tag != expected_tag:
        return None
    return plaintext


# ─── Convenience wrappers used by the rest of the system ─────────────────────

import os

def generate_ascon_key() -> bytes:
    """Generate a random 16-byte ASCON key."""
    return os.urandom(16)

def generate_nonce() -> bytes:
    """Generate a random 16-byte nonce."""
    return os.urandom(16)

def encrypt_fid(fid: str, key: bytes) -> tuple[bytes, bytes]:
    """
    Encrypt a Franchise ID string with ASCON-128.
    Returns (nonce, ciphertext+tag).
    """
    nonce = generate_nonce()
    ct = ascon_encrypt(key, nonce, b"FID", fid.encode())
    return nonce, ct

def decrypt_fid(nonce: bytes, ct: bytes, key: bytes) -> str | None:
    """Decrypt an ASCON-128 encrypted FID. Returns None on auth failure."""
    pt = ascon_decrypt(key, nonce, b"FID", ct)
    return pt.decode() if pt is not None else None

def encrypt_payload(data: dict, key: bytes) -> tuple[bytes, bytes]:
    """Encrypt a JSON payload dict with ASCON-128."""
    import json
    nonce = generate_nonce()
    ct = ascon_encrypt(key, nonce, b"PAYLOAD", json.dumps(data).encode())
    return nonce, ct

def decrypt_payload(nonce: bytes, ct: bytes, key: bytes) -> dict | None:
    """Decrypt an ASCON-128 payload. Returns None on auth failure."""
    import json
    pt = ascon_decrypt(key, nonce, b"PAYLOAD", ct)
    return json.loads(pt.decode()) if pt is not None else None

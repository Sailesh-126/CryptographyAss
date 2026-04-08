#!/usr/bin/env python3
"""
EV Charging Gateway — Flask API Server
=======================================
Exposes all gateway operations as JSON REST endpoints consumed by the frontend.
Run with:  python api_server.py
Default:   http://localhost:5000
"""

import sys, os, time, json, base64, traceback
sys.path.insert(0, os.path.dirname(__file__))

from flask import Flask, request, jsonify, send_from_directory

# ── import gateway modules ────────────────────────────────────────────────────
from grid.authority   import GridAuthority
from kiosk.kiosk      import ChargingKiosk
from utils.ascon      import (ascon_encrypt, ascon_decrypt,
                               generate_ascon_key, generate_nonce,
                               encrypt_fid, decrypt_fid)
from utils.hashing    import sha3_256_hex, generate_vmid
from utils.qr         import generate_qr_payload, parse_qr_payload
from grid.database    import get_all_blocks, verify_chain_integrity, get_session_logs
from quantum.shors_simulation import (
    generate_small_rsa_keypair, rsa_encrypt, encode_string_to_int,
    shors_algorithm_simulate, mod_inverse
)

# ── state (in-memory singletons for the session) ─────────────────────────────
grid    = GridAuthority()
kiosks: dict[str, ChargingKiosk] = {}   # kiosk_id -> ChargingKiosk
last_qr: dict[str, str]          = {}   # kiosk_id -> qr_payload

app = Flask(__name__, static_folder="frontend", static_url_path="")

def ok(data: dict):
    return jsonify({"ok": True,  **data})

def err(msg: str, code: int = 400):
    return jsonify({"ok": False, "message": msg}), code

# ─────────────────────────────────────────────────────────────────────────────
# STATIC
# ─────────────────────────────────────────────────────────────────────────────

@app.route("/")
def index():
    return send_from_directory("frontend", "index.html")


# ─────────────────────────────────────────────────────────────────────────────
# ZONES
# ─────────────────────────────────────────────────────────────────────────────

@app.route("/api/zones")
def api_zones():
    return ok({"zones": grid.list_zones()})


# ─────────────────────────────────────────────────────────────────────────────
# FRANCHISE
# ─────────────────────────────────────────────────────────────────────────────

@app.route("/api/franchise/register", methods=["POST"])
def api_register_franchise():
    d = request.json
    res = grid.register_franchise(
        name            = d["name"],
        zone_code       = d["zone_code"],
        password        = d["password"],
        initial_balance = float(d.get("initial_balance", 0))
    )
    if not res["success"]:
        return err(res["message"])

    # Show SHA-3 internals
    raw = f"{d['name']}:{d['password']}:{d['zone_code']}"
    sha_input = raw + ":..."   # includes timestamp seed
    sha_output = res["fid"]

    # Show ASCON key derivation detail
    key_bytes = bytes.fromhex(res["ascon_key_hex"])
    key_words = [int.from_bytes(key_bytes[i:i+4], 'big') for i in range(0, 16, 4)]

    return ok({
        **res,
        "crypto_detail": {
            "id_algo":      "SHA3-256 (Keccak-256)",
            "id_input":     f"{d['name']}:{d['password']}:{d['zone_code']}:<timestamp>",
            "id_truncated": f"First 16 hex chars → {res['fid']}",
            "ascon_key_hex": res["ascon_key_hex"],
            "ascon_key_words": [f"0x{w:08X}" for w in key_words],
            "ascon_key_note": "128-bit random key; shared securely with kiosk at provisioning"
        }
    })


@app.route("/api/franchise/info", methods=["GET"])
def api_franchise_info():
    fid = request.args.get("fid","").upper()
    f = grid.get_franchise_info(fid)
    if not f:
        return err("Franchise not found")
    f.pop("password_hash", None)
    return ok({"franchise": f})


@app.route("/api/franchise/topup", methods=["POST"])
def api_franchise_topup():
    d = request.json
    res = grid.top_up_franchise(d["fid"].upper(), float(d["amount"]))
    if not res["success"]:
        return err(res["message"])
    return ok(res)


# ─────────────────────────────────────────────────────────────────────────────
# EV OWNER
# ─────────────────────────────────────────────────────────────────────────────

@app.route("/api/owner/register", methods=["POST"])
def api_register_owner():
    d = request.json
    res = grid.register_ev_owner(
        name            = d["name"],
        mobile          = d["mobile"],
        zone_code       = d["zone_code"],
        password        = d["password"],
        pin             = d["pin"],
        initial_balance = float(d.get("initial_balance", 0))
    )
    if not res["success"]:
        return err(res["message"])

    pin_hash  = sha3_256_hex(d["pin"])
    vmid_raw  = f"{res['uid']}:{d['mobile']}"

    return ok({
        **res,
        "crypto_detail": {
            "uid_algo":      "SHA3-256(name:password:mobile:<ts>)[:16]",
            "uid":           res["uid"],
            "vmid_input":    vmid_raw,
            "vmid_algo":     "SHA3-256(uid:mobile)[:16]",
            "vmid":          res["vmid"],
            "pin_stored":    "SHA3-256(pin)  — raw PIN never stored",
            "pin_hash_preview": pin_hash[:16] + "..."
        }
    })


@app.route("/api/owner/info", methods=["GET"])
def api_owner_info():
    uid = request.args.get("uid","").upper()
    vmid = request.args.get("vmid","").upper()
    if uid:
        o = grid.get_owner_info_by_uid(uid)
    elif vmid:
        o = grid.get_owner_info_by_vmid(vmid)
    else:
        return err("provide uid or vmid")
    if not o:
        return err("Owner not found")
    o.pop("password_hash", None)
    o.pop("pin_hash", None)
    return ok({"owner": o})


@app.route("/api/owner/topup", methods=["POST"])
def api_owner_topup():
    d = request.json
    res = grid.top_up_ev_owner(d["uid"].upper(), float(d["amount"]))
    if not res["success"]:
        return err(res["message"])
    return ok(res)


@app.route("/api/owner/close", methods=["POST"])
def api_owner_close():
    d = request.json
    res = grid.close_ev_owner_account(d["uid"].upper())
    if not res["success"]:
        return err(res["message"])
    return ok(res)


# ─────────────────────────────────────────────────────────────────────────────
# KIOSK
# ─────────────────────────────────────────────────────────────────────────────

@app.route("/api/kiosk/init", methods=["POST"])
def api_kiosk_init():
    d = request.json
    kiosk_id  = d["kiosk_id"]
    fid       = d["fid"].upper()
    ascon_key = d["ascon_key_hex"]

    f = grid.get_franchise_info(fid)
    if not f:
        return err("Franchise not found")
    # Verify the ASCON key matches what the Grid issued
    if f["ascon_key_hex"] != ascon_key:
        return err("ASCON key mismatch — provisioning failed")

    kiosks[kiosk_id] = ChargingKiosk(kiosk_id, fid, ascon_key)
    return ok({"kiosk_id": kiosk_id, "fid": fid,
               "message": f"Kiosk {kiosk_id} provisioned for franchise {f['name']}"})


@app.route("/api/kiosk/generate_qr", methods=["POST"])
def api_kiosk_generate_qr():
    d = request.json
    kiosk_id = d["kiosk_id"]
    if kiosk_id not in kiosks:
        return err("Kiosk not initialised")

    kiosk = kiosks[kiosk_id]
    key   = kiosk.ascon_key
    fid   = kiosk.fid

    # --- run ASCON encrypt and expose every internal detail ---
    nonce       = generate_nonce()
    fid_bytes   = fid.encode()

    # Step through ASCON manually so we can show state
    from utils.ascon import (
        _bytes_to_state, _ascon_permutation, _pad
    )
    IV = (0x80400c0600000000).to_bytes(8, 'big')
    S0 = _bytes_to_state(IV + key + nonce)
    S_init = [f"0x{w:016X}" for w in S0]

    S1 = _ascon_permutation(list(S0), 12)
    S1[3] ^= int.from_bytes(key[:8], 'big')
    S1[4] ^= int.from_bytes(key[8:], 'big')
    S_after_init = [f"0x{w:016X}" for w in S1]

    # AD processing
    ad = b"FID"
    padded_ad = _pad(ad)
    S2 = list(S1)
    S2[0] ^= int.from_bytes(padded_ad[:8], 'big')
    S2 = _ascon_permutation(S2, 6)
    S2[4] ^= 1
    S_after_ad = [f"0x{w:016X}" for w in S2]

    # Encrypt
    from utils.ascon import ascon_encrypt
    ct_with_tag = ascon_encrypt(key, nonce, b"FID", fid_bytes)
    ct   = ct_with_tag[:-16]
    tag  = ct_with_tag[-16:]

    qr_payload = generate_qr_payload(nonce.hex(), ct_with_tag.hex())
    last_qr[kiosk_id] = qr_payload

    return ok({
        "qr_payload": qr_payload,
        "crypto_detail": {
            "algorithm":     "ASCON-128 (NIST LWC Standard)",
            "key_hex":       key.hex(),
            "nonce_hex":     nonce.hex(),
            "associated_data": "FID (hex: " + b"FID".hex() + ")",
            "plaintext_hex": fid_bytes.hex(),
            "plaintext_str": fid,
            "ciphertext_hex": ct.hex(),
            "tag_hex":       tag.hex(),
            "full_ct_hex":   ct_with_tag.hex(),
            "state_initial":   S_init,
            "state_after_init": S_after_init,
            "state_after_ad":  S_after_ad,
            "permutation_rounds_init": 12,
            "permutation_rounds_enc":  6,
            "qr_encoding":   "base64url(JSON({nonce, ct}))",
            "nonce_note":    "Fresh random 16-byte nonce per QR — prevents replay attacks"
        }
    })


@app.route("/api/kiosk/qr", methods=["GET"])
def api_get_qr():
    kiosk_id = request.args.get("kiosk_id","")
    if kiosk_id not in last_qr:
        return err("No QR generated yet for this kiosk")
    return ok({"qr_payload": last_qr[kiosk_id]})


# ─────────────────────────────────────────────────────────────────────────────
# PAYMENT
# ─────────────────────────────────────────────────────────────────────────────

@app.route("/api/pay", methods=["POST"])
def api_pay():
    d = request.json
    kiosk_id = d["kiosk_id"]
    vmid     = d["vmid"].upper()
    pin      = d["pin"]
    amount   = float(d["amount"])
    qr_str   = d.get("qr_payload") or last_qr.get(kiosk_id, "")

    if kiosk_id not in kiosks:
        return err("Kiosk not initialised")
    if not qr_str:
        return err("No QR code — generate one first")

    kiosk = kiosks[kiosk_id]

    # ── expose scan internals ──────────────────────────────────────────────
    parsed         = parse_qr_payload(qr_str)
    scan_nonce     = bytes.fromhex(parsed["nonce"])
    scan_ct        = bytes.fromhex(parsed["ct"])
    decrypted_fid  = decrypt_fid(scan_nonce, scan_ct, kiosk.ascon_key)
    qr_auth_ok     = decrypted_fid == kiosk.fid

    # ── expose pin hashing ────────────────────────────────────────────────
    pin_hash       = sha3_256_hex(pin)

    # ── encrypt auth payload ──────────────────────────────────────────────
    from utils.ascon import encrypt_payload
    auth_data = {
        "vmid":      vmid,
        "pin_hash":  pin_hash,
        "fid":       kiosk.fid,
        "amount":    amount,
        "timestamp": time.time()
    }
    pay_nonce, pay_ct = encrypt_payload(auth_data, kiosk.ascon_key)

    # ── call grid ─────────────────────────────────────────────────────────
    result = grid.process_payment_hashed(
        vmid     = vmid,
        pin_hash = pin_hash,
        fid      = kiosk.fid,
        amount   = amount
    )

    steps = [
        {"step": 1, "label": "QR Scan",        "ok": qr_auth_ok,
         "detail": f"ASCON-decrypt QR → FID={decrypted_fid or 'AUTH FAIL'}"},
        {"step": 2, "label": "PIN Hash",        "ok": True,
         "detail": f"SHA3-256('{pin}') = {pin_hash[:16]}..."},
        {"step": 3, "label": "Payload Encrypt", "ok": True,
         "detail": f"ASCON-encrypt(vmid+pin_hash+fid+amount) → {pay_ct.hex()[:24]}..."},
        {"step": 4, "label": "Grid Auth",       "ok": result["success"],
         "detail": result["message"]},
        {"step": 5, "label": "Blockchain",      "ok": result["success"],
         "detail": f"TX ID: {result.get('tx_id','—')[:24]}..." if result["success"] else "Not recorded"},
        {"step": 6, "label": "Hardware Unlock", "ok": result["success"],
         "detail": "Charging connector released" if result["success"] else "Connector locked"},
    ]

    return ok({
        **result,
        "steps": steps,
        "crypto_detail": {
            "qr_nonce":           parsed["nonce"],
            "qr_ct_hex":          parsed["ct"][:32] + "...",
            "decrypted_fid":      decrypted_fid or "AUTH FAILED",
            "pin_sha3":           pin_hash,
            "payload_nonce":      pay_nonce.hex(),
            "payload_ct_preview": pay_ct.hex()[:32] + "...",
            "grid_tx_id":         result.get("tx_id",""),
            "block_hash":         result.get("block_hash","")
        }
    })


@app.route("/api/refund", methods=["POST"])
def api_refund():
    d = request.json
    res = grid.process_refund(d["tx_id"], d.get("reason","Hardware failure"))
    if not res["success"]:
        return err(res["message"])
    return ok(res)


# ─────────────────────────────────────────────────────────────────────────────
# BLOCKCHAIN
# ─────────────────────────────────────────────────────────────────────────────

@app.route("/api/blockchain")
def api_blockchain():
    blocks = get_all_blocks()
    valid  = verify_chain_integrity()
    return ok({"blocks": blocks, "chain_valid": valid})


@app.route("/api/logs")
def api_logs():
    uid  = request.args.get("uid","") or None
    logs = get_session_logs(uid)
    return ok({"logs": logs})


# ─────────────────────────────────────────────────────────────────────────────
# QUANTUM / SHOR'S
# ─────────────────────────────────────────────────────────────────────────────

@app.route("/api/quantum/attack", methods=["POST"])
def api_quantum_attack():
    d    = request.json
    vmid = d.get("vmid", "ABCD1234EFGH5678")
    pin  = d.get("pin",  "7291")

    # Generate small RSA keypair
    pub_key, priv_key, p_secret, q_secret = generate_small_rsa_keypair(bits=16)
    e, N = pub_key
    true_d, _ = priv_key

    # Encrypt
    protected = f"{vmid}:{pin}"
    encoded   = encode_string_to_int(protected, N)
    ciphertext_vals = [rsa_encrypt(m, pub_key) for m in encoded]

    # Run Shor's
    t0     = time.time()
    result = shors_algorithm_simulate(N)
    elapsed_ms = (time.time() - t0) * 1000

    if result is None:
        return err("Shor's factoring failed (rare for small N)")

    p_found, q_found = result
    phi = (p_found - 1) * (q_found - 1)

    try:
        d_recovered = int(mod_inverse(e, phi))
    except Exception:
        return err("Could not recover private key")

    # Decrypt
    recovered_key = (d_recovered, N)
    from quantum.shors_simulation import rsa_decrypt, decode_int_to_string
    decrypted_ints = [rsa_decrypt(c, recovered_key) for c in ciphertext_vals]
    decrypted_text = decode_int_to_string(decrypted_ints)
    attack_success = (decrypted_text == protected)

    # Build step-by-step story
    steps = [
        {"step": 1, "label": "RSA Key Generation",
         "detail": f"p={p_secret}, q={q_secret} → N=p×q={N}  |  e={e}  |  d={true_d} (private)",
         "math":   f"φ(N) = (p-1)(q-1) = {(p_secret-1)*(q_secret-1)}"},
        {"step": 2, "label": "Encrypt VMID+PIN via RSA",
         "detail": f"Plaintext: '{protected}'",
         "math":   f"c = m^e mod N  |  First 3 chars → {ciphertext_vals[:3]}"},
        {"step": 3, "label": "Shor's: Factor N",
         "detail": f"Quantum period-finding on f(x)=a^x mod {N}",
         "math":   f"Found p={p_found}, q={q_found}  in {elapsed_ms:.2f} ms"},
        {"step": 4, "label": "Reconstruct Private Key",
         "detail": f"φ(N) = ({p_found}-1)×({q_found}-1) = {phi}",
         "math":   f"d = e⁻¹ mod φ(N) = {d_recovered}  (true d = {true_d}, match: {d_recovered==true_d})"},
        {"step": 5, "label": "Decrypt Intercepted Data",
         "detail": f"m = c^d mod N applied to all chars",
         "math":   f"Recovered: '{decrypted_text}'  |  Attack {'SUCCEEDED' if attack_success else 'FAILED'}"},
    ]

    return ok({
        "N": N, "e": e, "p": p_found, "q": q_found,
        "true_d": true_d, "recovered_d": d_recovered,
        "plaintext": protected,
        "ciphertext_sample": ciphertext_vals[:6],
        "decrypted": decrypted_text,
        "attack_success": attack_success,
        "elapsed_ms": round(elapsed_ms, 3),
        "steps": steps
    })


# ─────────────────────────────────────────────────────────────────────────────

if __name__ == "__main__":
    print("\n╔══════════════════════════════════════════════════════╗")
    print("║  EV Charging Gateway API  →  http://localhost:5000   ║")
    print("╚══════════════════════════════════════════════════════╝\n")
    app.run(debug=False, port=5000)

# Secure Centralized EV Charging Payment Gateway
### BITS F463 Cryptography — Term Project 2025-26

---

## Overview

A fully simulated, cryptographically secure EV Charging Payment Gateway implementing:

- **ASCON-128** (NIST Lightweight Cryptography Standard) for QR code and session encryption
- **SHA-3 / Keccak-256** for ID generation and transaction hashing
- **Blockchain Ledger** (SQLite-backed) for immutable transaction records
- **Shor's Algorithm Simulation** (via sympy) to demonstrate RSA vulnerability
- **Interactive Web Frontend** exposing all cryptographic internals in real time

---

## Project Structure

```
ev_charging_gateway/
│
├── main.py                      # CLI entry point (--demo mode)
├── api_server.py                # Flask REST API server (for frontend)
│
├── frontend/
│   └── index.html               # Single-page interactive frontend
│
├── grid/
│   ├── authority.py             # GridAuthority class
│   ├── database.py              # SQLite schema + CRUD
│   └── payment_hashed.py        # Hashed-PIN payment path (kiosk relay)
│
├── kiosk/
│   └── kiosk.py                 # ChargingKiosk (QR, session relay)
│
├── user/
│   └── ev_owner.py              # EVOwnerDevice
│
├── quantum/
│   └── shors_simulation.py      # RSA + Shor's attack simulation
│
└── utils/
    ├── ascon.py                  # Pure-Python ASCON-128
    ├── hashing.py                # SHA-3, ID/VMID generation
    └── qr.py                     # QR payload encoding/decoding
```

---

## Requirements

Python **3.10+** with standard library, plus:

```
sympy
flask
```

Install with:
```bash
pip install sympy flask
```

No other external dependencies. ASCON is implemented from scratch in `utils/ascon.py`.

---

## How to Run

### Option 1 — Interactive Web Frontend (recommended)

```bash
cd ev_charging_gateway
python api_server.py
```

Then open **http://localhost:5000** in your browser.

The frontend provides a full walkthrough of the system:

| Panel | What it shows |
|---|---|
| **Overview** | Live stats, system architecture diagram, crypto stack |
| **Franchise** | Register a station; SHA-3 FID derivation; ASCON key generation detail |
| **EV Owner** | Register user; UID/VMID SHA-3 derivation; PIN hashing internals |
| **Kiosk Setup** | Provision kiosk; generate encrypted QR code (real scannable QR); ASCON-128 state walkthrough (S[0]...S[4] after each permutation phase) |
| **Payment Flow** | Animated 6-step flow: QR scan to PIN hash to ASCON encrypt to Grid auth to Blockchain to Hardware unlock; full crypto detail per step |
| **Blockchain** | Live append-only ledger; full TX IDs, block hashes, prev-hashes; chain integrity indicator |
| **Audit Logs** | Real-time event log from Grid Authority |
| **Quantum Attack** | Step-by-step Shor's Algorithm animation; RSA factoring; private key recovery; decrypted VMID+PIN |
| **ASCON Internals** | State grid visualizer; before/after each permutation stage |

### Option 2 — Automated CLI Demo

```bash
cd ev_charging_gateway
python main.py --demo
```

Runs a complete end-to-end demonstration including all edge cases without any user input.

### Option 3 — Interactive CLI Menu

```bash
cd ev_charging_gateway
python main.py
```

---

## Frontend Walkthrough (Step-by-Step Demo)

1. **Start the server**: `python api_server.py`
2. **Open** http://localhost:5000
3. **Register a Franchise** (Grid Authority > Franchise tab)
   - Fill station name, pick a zone, set password and balance
   - Click "Register Station"
   - See: SHA-3 FID derivation shown, ASCON key (as 32-bit words) displayed
   - FID and ASCON key are auto-filled into Kiosk Setup
4. **Register an EV Owner** (Grid Authority > EV Owner tab)
   - Fill name, mobile, zone, password, PIN, balance
   - See: UID and VMID SHA-3 derivation shown; PIN stored only as hash
   - VMID is auto-filled into Payment Flow
5. **Set up the Kiosk** (Charging Station > Kiosk Setup)
   - Hit "Provision Kiosk" (FID/key are pre-filled from step 3)
   - Hit "Generate Encrypted QR"
   - See: A real scannable QR code appears; ASCON-128 internals shown below it
     including all 5 state words (S[0] to S[4]) after initialization and after AD processing
6. **Make a Payment** (Charging Station > Payment Flow)
   - Enter VMID (pre-filled from step 4), PIN, amount
   - Hit "Pay Now"
   - Watch the 6-step animated flow: each step lights up green/red showing QR decrypt,
     PIN hash, payload encrypt, Grid auth, blockchain record, hardware unlock
   - Crypto detail shows the exact nonces, ciphertext previews, TX ID, block hash
7. **Test Edge Cases**:
   - Wrong PIN: step 4 fails red
   - Insufficient balance: step 4 fails with balance info
   - Click "Trigger Refund": adds a dispute block to blockchain
8. **View Blockchain**: see every block with full TX ID, hash, prev-hash chain
9. **Run Quantum Attack**: watch Shor's Algorithm animate step by step,
   recovering the RSA private key and decrypting the intercepted VMID+PIN

---

## Cryptographic Design

### 1. ASCON-128 (Lightweight Cryptography)

Used for:
- Encrypting the Franchise ID (FID) inside the QR code
- Encrypting the auth payload sent from kiosk to grid (VMID, PIN hash, amount)

The ASCON key is generated by the Grid Authority at franchise registration and shared with the
kiosk at provisioning. Each QR code uses a fresh random 16-byte nonce preventing replay attacks.

ASCON-128 structure (pure Python, no external library):

```
State: [S[0], S[1], S[2], S[3], S[4]]  (each 64-bit = 320-bit total)

Initialization:   S <- (IV || key || nonce) -> p12 -> XOR key into S[3],S[4]
AD processing:    S[0] ^= padded_AD_block -> p6  (per 8-byte block)
                  S[4] ^= 1  (domain separation)
Encryption:       S[0] ^= plaintext_block -> output S[0] -> p6  (per block)
                  Final partial block padded with 0x80 then zeros
Finalization:     XOR key -> p12 -> XOR key -> tag = S[3] || S[4]
```

### 2. SHA-3 / Keccak-256

- FID/UID: SHA3-256(name + password + zone + timestamp)[:16] as 16-digit hex
- VMID: SHA3-256(uid + mobile)[:16]
- PIN/password: stored only as SHA3-256 hash — raw values never stored
- Transaction ID: SHA3-256(uid + fid + timestamp + amount)
- Block hash: SHA3-256(prev_hash + tx_id + timestamp + uid + fid + amount + dispute_flag)

### 3. Blockchain Ledger

- Each successful payment creates a new block
- Stored in SQLite (grid/grid_authority.db)
- Integrity verified by checking each block's prev_hash against the previous block's hash
- Dispute/refund blocks are appended (never deleted) with dispute_flag=1 and negative amount

### 4. Quantum Attack Demonstration (Shor's Algorithm)

Steps simulated:
1. Small RSA key pair generated (deliberately small for demo)
2. EV Owner VMID and PIN "transmitted" via RSA encryption
3. Shor's Algorithm factors the RSA modulus N = p x q via classical period-finding
4. Private key d = e^-1 mod phi(N) reconstructed from recovered factors
5. Intercepted ciphertext fully decrypted: VMID and PIN recovered

This demonstrates why ASCON (symmetric AEAD) replaces RSA in this system.

---

## Entities and Roles

| Entity | Role |
|---|---|
| Grid Authority | Central authority: registration, payment authorization, blockchain |
| Franchise | Charging station owner: receives QR, gets credited on payment |
| EV Owner | Driver: scans QR, provides VMID + PIN + amount |
| Charging Kiosk | Intermediary: encrypts FID for QR, relays auth, unlocks hardware |

---

## Edge Cases Handled

| Case | Handling |
|---|---|
| Insufficient balance | Grid rejects; kiosk notifies user |
| Invalid PIN | Grid rejects; PIN never stored/transmitted in plain text |
| Hardware failure after payment | Refund block appended; balance restored |
| Account closed mid-session | Deactivated accounts rejected at Grid |
| Invalid/tampered QR | ASCON auth tag verification fails -> session rejected |
| Chain tampering | verify_chain_integrity() detects prev_hash mismatch |

---

## Database Schema (SQLite)

| Table | Contents |
|---|---|
| energy_providers | 3 providers (Tata Power, Adani, ChargePoint) |
| zones | 9 zones (3 per provider) |
| franchises | FID, name, zone, hashed password, balance, ASCON key |
| ev_owners | UID, VMID, mobile, zone, hashed PIN, hashed password, balance |
| blockchain_ledger | Full transaction chain with hashes |
| session_log | Audit trail of all events |

---

## API Endpoints (used by frontend)

| Method | Path | Description |
|---|---|---|
| GET | /api/zones | List all energy providers and zones |
| POST | /api/franchise/register | Register a franchise |
| GET | /api/franchise/info?fid= | Get franchise details |
| POST | /api/franchise/topup | Top up franchise balance |
| POST | /api/owner/register | Register an EV owner |
| GET | /api/owner/info?uid= | Get owner details |
| POST | /api/owner/topup | Top up owner balance |
| POST | /api/owner/close | Close owner account |
| POST | /api/kiosk/init | Provision a kiosk |
| POST | /api/kiosk/generate_qr | Generate encrypted QR (returns ASCON internals) |
| POST | /api/pay | Process payment (returns step-by-step crypto detail) |
| POST | /api/refund | Trigger hardware-failure refund |
| GET | /api/blockchain | Full blockchain ledger |
| GET | /api/logs | Audit event log |
| POST | /api/quantum/attack | Run Shor's Algorithm simulation |

---

## Assumptions

1. The ASCON key is provisioned to the kiosk securely at setup time.
2. Each kiosk is bound to exactly one franchise FID.
3. A new QR code (new nonce) is generated per session start -- prevents replay attacks.
4. PINs are 4-6 digits, hashed with SHA-3 before transmission and storage.
5. The PIN hash (not raw PIN) is transmitted from kiosk to grid over the ASCON channel.
6. Hardware failure after payment: a refund block is appended; original block is never modified.
7. Account closure is immediate -- any in-flight authorized session completes; new sessions rejected.
8. Balances are in Indian Rupees (Rs).
9. Shor's demo uses small RSA primes; the mathematical steps are identical to a real quantum attack.

---

## Team Members

Vishisht TB - 2023A7PS0042H  
Harsh Gunda - 2023AAPS0246H  
Sailesh Nichenametla - 2023A7PS0147H  
Aditya Prakash Jois - 2023A7PS0126H  
Mohammed Zeeshan Valappil - 2023AAPS0244H

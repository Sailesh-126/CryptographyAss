"""
Grid Authority Database
=======================
SQLite-backed persistent storage for:
  - Energy providers and zones
  - Franchise accounts
  - EV Owner (user) accounts
  - Blockchain ledger
  - ASCON session keys (for kiosk-grid secure channel)

All sensitive fields (PIN, passwords) are stored as SHA3-256 hashes.
"""

import sqlite3
import os
import json
import time

DB_PATH = os.path.join(os.path.dirname(__file__), "grid_authority.db")


def get_connection() -> sqlite3.Connection:
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("PRAGMA foreign_keys=ON")
    return conn


def initialize_database():
    """Create all tables and seed initial energy providers + zones."""
    conn = get_connection()
    cur = conn.cursor()

    # ── Energy Providers ─────────────────────────────────────────────────────
    cur.execute("""
        CREATE TABLE IF NOT EXISTS energy_providers (
            provider_id   TEXT PRIMARY KEY,
            name          TEXT NOT NULL UNIQUE
        )
    """)

    # ── Zones (3 per provider) ────────────────────────────────────────────────
    cur.execute("""
        CREATE TABLE IF NOT EXISTS zones (
            zone_code     TEXT PRIMARY KEY,
            provider_id   TEXT NOT NULL,
            region_name   TEXT NOT NULL,
            FOREIGN KEY (provider_id) REFERENCES energy_providers(provider_id)
        )
    """)

    # ── Franchise Accounts ────────────────────────────────────────────────────
    cur.execute("""
        CREATE TABLE IF NOT EXISTS franchises (
            fid           TEXT PRIMARY KEY,          -- 16-digit hex
            name          TEXT NOT NULL,
            zone_code     TEXT NOT NULL,
            password_hash TEXT NOT NULL,             -- SHA3-256
            balance       REAL NOT NULL DEFAULT 0.0,
            ascon_key_hex TEXT,                      -- shared ASCON key with kiosk
            created_at    REAL NOT NULL,
            is_active     INTEGER NOT NULL DEFAULT 1,
            FOREIGN KEY (zone_code) REFERENCES zones(zone_code)
        )
    """)

    # ── EV Owner Accounts ─────────────────────────────────────────────────────
    cur.execute("""
        CREATE TABLE IF NOT EXISTS ev_owners (
            uid           TEXT PRIMARY KEY,          -- 16-digit hex
            name          TEXT NOT NULL,
            mobile        TEXT NOT NULL UNIQUE,
            vmid          TEXT NOT NULL UNIQUE,      -- 16-digit hex
            zone_code     TEXT NOT NULL,
            pin_hash      TEXT NOT NULL,             -- SHA3-256
            password_hash TEXT NOT NULL,
            balance       REAL NOT NULL DEFAULT 0.0,
            created_at    REAL NOT NULL,
            is_active     INTEGER NOT NULL DEFAULT 1,
            FOREIGN KEY (zone_code) REFERENCES zones(zone_code)
        )
    """)

    # ── Blockchain Ledger ─────────────────────────────────────────────────────
    cur.execute("""
        CREATE TABLE IF NOT EXISTS blockchain_ledger (
            block_id       INTEGER PRIMARY KEY AUTOINCREMENT,
            block_hash     TEXT NOT NULL UNIQUE,
            prev_hash      TEXT NOT NULL,
            tx_id          TEXT NOT NULL UNIQUE,     -- SHA3-256 of uid+fid+ts+amt
            uid            TEXT NOT NULL,
            fid            TEXT NOT NULL,
            amount         REAL NOT NULL,
            timestamp      REAL NOT NULL,
            dispute_flag   INTEGER NOT NULL DEFAULT 0,  -- 0=normal, 1=dispute/refund
            status         TEXT NOT NULL DEFAULT 'SUCCESS',
            notes          TEXT
        )
    """)

    # ── Session Log (for audit trail) ─────────────────────────────────────────
    cur.execute("""
        CREATE TABLE IF NOT EXISTS session_log (
            log_id      INTEGER PRIMARY KEY AUTOINCREMENT,
            uid         TEXT,
            fid         TEXT,
            event       TEXT NOT NULL,
            details     TEXT,
            timestamp   REAL NOT NULL
        )
    """)

    conn.commit()
    _seed_providers_and_zones(cur, conn)
    conn.close()
    print("[DB] Database initialized successfully.")


def _seed_providers_and_zones(cur, conn):
    """Insert 3 energy providers with 3 zones each if not already present."""
    providers = [
        ("TATA",   "Tata Power"),
        ("ADANI",  "Adani Electricity"),
        ("CHRGPT", "ChargePoint"),
    ]
    zones = [
        # (zone_code, provider_id, region_name)
        ("TATA-N", "TATA",   "Tata Power North"),
        ("TATA-S", "TATA",   "Tata Power South"),
        ("TATA-W", "TATA",   "Tata Power West"),
        ("ADAN-E", "ADANI",  "Adani East"),
        ("ADAN-W", "ADANI",  "Adani West"),
        ("ADAN-C", "ADANI",  "Adani Central"),
        ("CHRG-A", "CHRGPT", "ChargePoint Alpha"),
        ("CHRG-B", "CHRGPT", "ChargePoint Beta"),
        ("CHRG-G", "CHRGPT", "ChargePoint Gamma"),
    ]
    for pid, pname in providers:
        cur.execute("INSERT OR IGNORE INTO energy_providers VALUES (?,?)", (pid, pname))
    for zcode, pid, rname in zones:
        cur.execute("INSERT OR IGNORE INTO zones VALUES (?,?,?)", (zcode, pid, rname))
    conn.commit()


# ─── Provider / Zone helpers ─────────────────────────────────────────────────

def get_all_zones() -> list[dict]:
    conn = get_connection()
    rows = conn.execute("""
        SELECT z.zone_code, z.region_name, p.name as provider_name
        FROM zones z JOIN energy_providers p ON z.provider_id = p.provider_id
        ORDER BY p.name, z.zone_code
    """).fetchall()
    conn.close()
    return [dict(r) for r in rows]


def zone_exists(zone_code: str) -> bool:
    conn = get_connection()
    row = conn.execute("SELECT 1 FROM zones WHERE zone_code=?", (zone_code,)).fetchone()
    conn.close()
    return row is not None


# ─── Franchise CRUD ──────────────────────────────────────────────────────────

def register_franchise(fid: str, name: str, zone_code: str,
                        password_hash: str, initial_balance: float,
                        ascon_key_hex: str) -> bool:
    """Insert a new franchise. Returns False if FID already exists."""
    conn = get_connection()
    try:
        conn.execute("""
            INSERT INTO franchises (fid, name, zone_code, password_hash, balance, ascon_key_hex, created_at)
            VALUES (?,?,?,?,?,?,?)
        """, (fid, name, zone_code, password_hash, initial_balance, ascon_key_hex, time.time()))
        conn.commit()
        return True
    except sqlite3.IntegrityError:
        return False
    finally:
        conn.close()


def get_franchise(fid: str) -> dict | None:
    conn = get_connection()
    row = conn.execute("SELECT * FROM franchises WHERE fid=?", (fid,)).fetchone()
    conn.close()
    return dict(row) if row else None


def get_franchise_by_name(name: str) -> dict | None:
    conn = get_connection()
    row = conn.execute("SELECT * FROM franchises WHERE name=?", (name,)).fetchone()
    conn.close()
    return dict(row) if row else None


def update_franchise_balance(fid: str, new_balance: float):
    conn = get_connection()
    conn.execute("UPDATE franchises SET balance=? WHERE fid=?", (new_balance, fid))
    conn.commit()
    conn.close()


def deactivate_franchise(fid: str):
    conn = get_connection()
    conn.execute("UPDATE franchises SET is_active=0 WHERE fid=?", (fid,))
    conn.commit()
    conn.close()


# ─── EV Owner CRUD ───────────────────────────────────────────────────────────

def register_ev_owner(uid: str, name: str, mobile: str, vmid: str,
                       zone_code: str, pin_hash: str,
                       password_hash: str, initial_balance: float) -> bool:
    conn = get_connection()
    try:
        conn.execute("""
            INSERT INTO ev_owners (uid, name, mobile, vmid, zone_code, pin_hash, password_hash, balance, created_at)
            VALUES (?,?,?,?,?,?,?,?,?)
        """, (uid, name, mobile, vmid, zone_code, pin_hash, password_hash, initial_balance, time.time()))
        conn.commit()
        return True
    except sqlite3.IntegrityError:
        return False
    finally:
        conn.close()


def get_ev_owner_by_vmid(vmid: str) -> dict | None:
    conn = get_connection()
    row = conn.execute("SELECT * FROM ev_owners WHERE vmid=?", (vmid,)).fetchone()
    conn.close()
    return dict(row) if row else None


def get_ev_owner_by_uid(uid: str) -> dict | None:
    conn = get_connection()
    row = conn.execute("SELECT * FROM ev_owners WHERE uid=?", (uid,)).fetchone()
    conn.close()
    return dict(row) if row else None


def update_ev_owner_balance(uid: str, new_balance: float):
    conn = get_connection()
    conn.execute("UPDATE ev_owners SET balance=? WHERE uid=?", (new_balance, uid))
    conn.commit()
    conn.close()


def deactivate_ev_owner(uid: str):
    conn = get_connection()
    conn.execute("UPDATE ev_owners SET is_active=0 WHERE uid=?", (uid,))
    conn.commit()
    conn.close()


# ─── Blockchain Ledger ───────────────────────────────────────────────────────

def get_latest_block_hash() -> str:
    """Return the hash of the most recent block, or genesis hash if empty."""
    conn = get_connection()
    row = conn.execute(
        "SELECT block_hash FROM blockchain_ledger ORDER BY block_id DESC LIMIT 1"
    ).fetchone()
    conn.close()
    return row["block_hash"] if row else "0" * 64  # genesis


def add_block(block_hash: str, prev_hash: str, tx_id: str,
              uid: str, fid: str, amount: float, timestamp: float,
              dispute_flag: bool = False, status: str = "SUCCESS", notes: str = "") -> bool:
    conn = get_connection()
    try:
        conn.execute("""
            INSERT INTO blockchain_ledger
            (block_hash, prev_hash, tx_id, uid, fid, amount, timestamp, dispute_flag, status, notes)
            VALUES (?,?,?,?,?,?,?,?,?,?)
        """, (block_hash, prev_hash, tx_id, uid, fid, amount, timestamp,
              1 if dispute_flag else 0, status, notes))
        conn.commit()
        return True
    except sqlite3.IntegrityError:
        return False
    finally:
        conn.close()


def get_all_blocks() -> list[dict]:
    conn = get_connection()
    rows = conn.execute(
        "SELECT * FROM blockchain_ledger ORDER BY block_id ASC"
    ).fetchall()
    conn.close()
    return [dict(r) for r in rows]


def get_blocks_by_uid(uid: str) -> list[dict]:
    conn = get_connection()
    rows = conn.execute(
        "SELECT * FROM blockchain_ledger WHERE uid=? ORDER BY block_id ASC", (uid,)
    ).fetchall()
    conn.close()
    return [dict(r) for r in rows]


def verify_chain_integrity() -> bool:
    """Verify that every block's prev_hash matches the previous block's hash."""
    from utils.hashing import hash_block
    blocks = get_all_blocks()
    if not blocks:
        return True
    for i in range(1, len(blocks)):
        if blocks[i]["prev_hash"] != blocks[i-1]["block_hash"]:
            return False
    return True


# ─── Session Log ─────────────────────────────────────────────────────────────

def log_event(uid: str, fid: str, event: str, details: str = ""):
    conn = get_connection()
    conn.execute("""
        INSERT INTO session_log (uid, fid, event, details, timestamp)
        VALUES (?,?,?,?,?)
    """, (uid, fid, event, details, time.time()))
    conn.commit()
    conn.close()


def get_session_logs(uid: str = None) -> list[dict]:
    conn = get_connection()
    if uid:
        rows = conn.execute(
            "SELECT * FROM session_log WHERE uid=? ORDER BY log_id DESC", (uid,)
        ).fetchall()
    else:
        rows = conn.execute(
            "SELECT * FROM session_log ORDER BY log_id DESC LIMIT 50"
        ).fetchall()
    conn.close()
    return [dict(r) for r in rows]

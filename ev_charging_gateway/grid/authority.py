"""
Grid Authority
==============
Central governing body responsible for:
  - Registering franchises and EV owners
  - Verifying payment requests
  - Recording transactions to the blockchain ledger
  - Managing energy account balances
"""

import time
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))

from grid.database import (
    initialize_database, zone_exists, get_all_zones,
    register_franchise, get_franchise, update_franchise_balance, deactivate_franchise,
    register_ev_owner, get_ev_owner_by_vmid, get_ev_owner_by_uid, update_ev_owner_balance,
    deactivate_ev_owner, get_latest_block_hash, add_block, get_all_blocks,
    get_blocks_by_uid, verify_chain_integrity, log_event
)
from utils.hashing import (
    sha3_256_hex, generate_id_16, generate_transaction_id,
    hash_block, generate_vmid
)
from utils.ascon import generate_ascon_key


class GridAuthority:
    """
    Singleton-style Grid Authority that manages all registration and
    transaction processing for the EV Charging Payment Gateway.
    """

    def __init__(self):
        initialize_database()
        print("[Grid] Grid Authority initialized.")

    # ─── Zone / Provider Info ─────────────────────────────────────────────

    def list_zones(self) -> list[dict]:
        return get_all_zones()

    def print_zones(self):
        print("\n" + "="*60)
        print(" AVAILABLE ENERGY PROVIDERS & ZONES")
        print("="*60)
        zones = self.list_zones()
        current_provider = None
        for z in zones:
            if z["provider_name"] != current_provider:
                current_provider = z["provider_name"]
                print(f"\n  Provider: {current_provider}")
                print(f"  {'Zone Code':<12} {'Region'}")
                print(f"  {'-'*30}")
            print(f"  {z['zone_code']:<12} {z['region_name']}")
        print()

    # ─── Franchise Registration ───────────────────────────────────────────

    def register_franchise(self, name: str, zone_code: str,
                            password: str, initial_balance: float = 0.0) -> dict:
        """
        Register a new charging station franchise.
        Returns dict with 'success', 'fid', 'ascon_key_hex', 'message'.
        """
        if not zone_exists(zone_code):
            return {"success": False, "message": f"Zone '{zone_code}' does not exist."}

        # FID = first 16 hex chars of SHA3-256(name + time + password)
        fid = generate_id_16(name, password, extra=zone_code)
        password_hash = sha3_256_hex(password)

        # Generate a shared ASCON key for kiosk communication
        ascon_key = generate_ascon_key()
        ascon_key_hex = ascon_key.hex()

        ok = register_franchise(fid, name, zone_code, password_hash,
                                 initial_balance, ascon_key_hex)
        if not ok:
            return {"success": False, "message": "Franchise name already registered or ID collision."}

        log_event(None, fid, "FRANCHISE_REGISTERED", f"name={name}, zone={zone_code}")
        return {
            "success": True,
            "fid": fid,
            "ascon_key_hex": ascon_key_hex,
            "message": f"Franchise '{name}' registered. FID: {fid}"
        }

    def authenticate_franchise(self, fid: str, password: str) -> bool:
        """Verify franchise credentials."""
        f = get_franchise(fid)
        if not f or not f["is_active"]:
            return False
        return f["password_hash"] == sha3_256_hex(password)

    # ─── EV Owner Registration ────────────────────────────────────────────

    def register_ev_owner(self, name: str, mobile: str, zone_code: str,
                           password: str, pin: str,
                           initial_balance: float = 0.0) -> dict:
        """
        Register a new EV owner.
        Returns dict with 'success', 'uid', 'vmid', 'message'.
        """
        if not zone_exists(zone_code):
            return {"success": False, "message": f"Zone '{zone_code}' does not exist."}

        uid = generate_id_16(name, password, extra=mobile)
        vmid = generate_vmid(uid, mobile)
        pin_hash = sha3_256_hex(pin)
        password_hash = sha3_256_hex(password)

        ok = register_ev_owner(uid, name, mobile, vmid, zone_code,
                                pin_hash, password_hash, initial_balance)
        if not ok:
            return {"success": False,
                    "message": "Mobile number already registered or ID collision."}

        log_event(uid, None, "USER_REGISTERED", f"name={name}, zone={zone_code}")
        return {
            "success": True,
            "uid": uid,
            "vmid": vmid,
            "message": f"EV Owner '{name}' registered. UID: {uid}, VMID: {vmid}"
        }

    def authenticate_ev_owner(self, uid: str, password: str) -> bool:
        owner = get_ev_owner_by_uid(uid)
        if not owner or not owner["is_active"]:
            return False
        return owner["password_hash"] == sha3_256_hex(password)

    # ─── Balance Management ───────────────────────────────────────────────

    def top_up_ev_owner(self, uid: str, amount: float) -> dict:
        owner = get_ev_owner_by_uid(uid)
        if not owner:
            return {"success": False, "message": "EV Owner not found."}
        new_balance = owner["balance"] + amount
        update_ev_owner_balance(uid, new_balance)
        log_event(uid, None, "TOP_UP", f"amount={amount}, new_balance={new_balance}")
        return {"success": True, "new_balance": new_balance,
                "message": f"Balance topped up. New balance: ₹{new_balance:.2f}"}

    def top_up_franchise(self, fid: str, amount: float) -> dict:
        f = get_franchise(fid)
        if not f:
            return {"success": False, "message": "Franchise not found."}
        new_balance = f["balance"] + amount
        update_franchise_balance(fid, new_balance)
        return {"success": True, "new_balance": new_balance}

    def close_ev_owner_account(self, uid: str) -> dict:
        """Handle account closure mid-session assumption: balance refunded to ₹0, account deactivated."""
        owner = get_ev_owner_by_uid(uid)
        if not owner:
            return {"success": False, "message": "User not found."}
        deactivate_ev_owner(uid)
        log_event(uid, None, "ACCOUNT_CLOSED", f"remaining_balance={owner['balance']}")
        return {"success": True, "message": "Account closed. Any pending sessions will be rejected."}

    # ─── Transaction Processing ───────────────────────────────────────────

    def process_payment(self, vmid: str, pin: str, fid: str, amount: float) -> dict:
        """
        Core payment authorization called by the Charging Kiosk.

        Steps:
          1. Validate VMID exists and account is active
          2. Validate PIN
          3. Validate Franchise exists and is active
          4. Check EV Owner balance >= amount
          5. Debit EV Owner, credit Franchise
          6. Record to blockchain
          7. Return result

        Returns dict with 'success', 'tx_id', 'block_hash', 'message'.
        """
        timestamp = time.time()

        # 1. Validate VMID
        owner = get_ev_owner_by_vmid(vmid)
        if not owner:
            log_event(None, fid, "AUTH_FAIL", f"vmid={vmid} not found")
            return {"success": False, "message": "VMID not found."}
        if not owner["is_active"]:
            log_event(owner["uid"], fid, "AUTH_FAIL", "account inactive/closed")
            return {"success": False, "message": "EV Owner account is inactive."}

        uid = owner["uid"]

        # 2. Validate PIN
        if owner["pin_hash"] != sha3_256_hex(pin):
            log_event(uid, fid, "AUTH_FAIL", "invalid PIN")
            return {"success": False, "message": "Invalid PIN."}

        # 3. Validate Franchise
        franchise = get_franchise(fid)
        if not franchise:
            log_event(uid, fid, "AUTH_FAIL", "franchise not found")
            return {"success": False, "message": "Franchise not found."}
        if not franchise["is_active"]:
            log_event(uid, fid, "AUTH_FAIL", "franchise inactive")
            return {"success": False, "message": "Franchise account is inactive."}

        # 4. Check balance
        if owner["balance"] < amount:
            log_event(uid, fid, "AUTH_FAIL",
                      f"insufficient balance: {owner['balance']:.2f} < {amount:.2f}")
            return {
                "success": False,
                "message": f"Insufficient balance. Available: ₹{owner['balance']:.2f}, Required: ₹{amount:.2f}"
            }

        # 5. Debit / Credit
        update_ev_owner_balance(uid, owner["balance"] - amount)
        update_franchise_balance(fid, franchise["balance"] + amount)

        # 6. Record to blockchain
        tx_id = generate_transaction_id(uid, fid, timestamp, amount)
        prev_hash = get_latest_block_hash()
        block_hash = hash_block(prev_hash, tx_id, timestamp, uid, fid, amount, False)
        add_block(block_hash, prev_hash, tx_id, uid, fid, amount, timestamp,
                  dispute_flag=False, status="SUCCESS")

        log_event(uid, fid, "PAYMENT_SUCCESS",
                  f"amount={amount}, tx_id={tx_id[:12]}...")

        return {
            "success": True,
            "tx_id": tx_id,
            "block_hash": block_hash,
            "amount": amount,
            "uid": uid,
            "fid": fid,
            "message": f"Payment of ₹{amount:.2f} authorized successfully."
        }

    def process_refund(self, tx_id: str, reason: str = "Hardware failure") -> dict:
        """
        Add a reverse/dispute block for a failed hardware dispense after successful payment.
        Assumption: If payment succeeds but hardware fails, a refund block is added
        and the EV Owner's balance is restored.
        """
        # Find the original transaction
        blocks = get_all_blocks()
        original = next((b for b in blocks if b["tx_id"] == tx_id), None)
        if not original:
            return {"success": False, "message": "Transaction not found."}
        if original["dispute_flag"]:
            return {"success": False, "message": "Already disputed/refunded."}

        timestamp = time.time()
        uid = original["uid"]
        fid = original["fid"]
        amount = original["amount"]

        # Reverse the funds
        owner = get_ev_owner_by_uid(uid)
        franchise = get_franchise(fid)
        if owner:
            update_ev_owner_balance(uid, owner["balance"] + amount)
        if franchise:
            update_franchise_balance(fid, max(0, franchise["balance"] - amount))

        # Add dispute/refund block
        refund_tx_id = generate_transaction_id(uid, fid, timestamp, -amount)
        prev_hash = get_latest_block_hash()
        block_hash = hash_block(prev_hash, refund_tx_id, timestamp, uid, fid, -amount, True)
        add_block(block_hash, prev_hash, refund_tx_id, uid, fid, -amount, timestamp,
                  dispute_flag=True, status="REFUND", notes=reason)

        log_event(uid, fid, "REFUND_PROCESSED", f"original_tx={tx_id[:12]}..., reason={reason}")

        return {
            "success": True,
            "refund_tx_id": refund_tx_id,
            "message": f"Refund of ₹{amount:.2f} processed. Reason: {reason}"
        }

    # ─── Blockchain Inspection ────────────────────────────────────────────

    def print_blockchain(self):
        import datetime
        blocks = get_all_blocks()
        if not blocks:
            print("[Blockchain] No transactions recorded yet.")
            return

        valid = verify_chain_integrity()
        print(f"\n{'='*70}")
        print(f"  BLOCKCHAIN LEDGER  ({len(blocks)} blocks)  "
              f"| Chain Valid: {'✓' if valid else '✗ TAMPERED'}")
        print("="*70)
        for b in blocks:
            ts = datetime.datetime.fromtimestamp(b["timestamp"]).strftime("%Y-%m-%d %H:%M:%S")
            flag = " [DISPUTE/REFUND]" if b["dispute_flag"] else ""
            print(f"\n  Block #{b['block_id']}{flag}")
            print(f"  Time     : {ts}")
            print(f"  TX ID    : {b['tx_id'][:32]}...")
            print(f"  Hash     : {b['block_hash'][:32]}...")
            print(f"  Prev Hash: {b['prev_hash'][:32]}...")
            print(f"  UID      : {b['uid']}  FID: {b['fid']}")
            print(f"  Amount   : ₹{b['amount']:.2f}  Status: {b['status']}")
        print(f"\n{'='*70}\n")

    def get_user_statement(self, uid: str) -> list[dict]:
        return get_blocks_by_uid(uid)

    # ─── Account Info ─────────────────────────────────────────────────────

    def process_payment_hashed(self, vmid: str, pin_hash: str,
                                fid: str, amount: float) -> dict:
        """Called by kiosk with a pre-hashed PIN (never transmit raw PIN)."""
        from grid.payment_hashed import process_payment_hashed
        return process_payment_hashed(self, vmid, pin_hash, fid, amount)

    def get_franchise_info(self, fid: str) -> dict | None:
        return get_franchise(fid)

    def get_owner_info_by_vmid(self, vmid: str) -> dict | None:
        return get_ev_owner_by_vmid(vmid)

    def get_owner_info_by_uid(self, uid: str) -> dict | None:
        return get_ev_owner_by_uid(uid)

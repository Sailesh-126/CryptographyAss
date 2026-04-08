"""
Extension to GridAuthority: process_payment_hashed
Accepts a pre-hashed PIN (sent from the kiosk over the secure channel)
instead of raw PIN, to avoid ever transmitting plain-text PINs.
"""

import time
from grid.database import (
    get_ev_owner_by_vmid, get_ev_owner_by_uid, get_franchise,
    update_ev_owner_balance, update_franchise_balance,
    get_latest_block_hash, add_block, log_event
)
from utils.hashing import generate_transaction_id, hash_block


def process_payment_hashed(grid, vmid: str, pin_hash: str,
                             fid: str, amount: float) -> dict:
    """
    Identical to process_payment but accepts a pre-computed PIN hash.
    Called internally by the kiosk relay path.
    """
    timestamp = time.time()

    owner = get_ev_owner_by_vmid(vmid)
    if not owner:
        log_event(None, fid, "AUTH_FAIL", f"vmid={vmid} not found")
        return {"success": False, "message": "VMID not found."}
    if not owner["is_active"]:
        log_event(owner["uid"], fid, "AUTH_FAIL", "account inactive/closed")
        return {"success": False, "message": "EV Owner account is inactive."}

    uid = owner["uid"]

    if owner["pin_hash"] != pin_hash:
        log_event(uid, fid, "AUTH_FAIL", "invalid PIN hash")
        return {"success": False, "message": "Invalid PIN."}

    franchise = get_franchise(fid)
    if not franchise or not franchise["is_active"]:
        log_event(uid, fid, "AUTH_FAIL", "franchise not found or inactive")
        return {"success": False, "message": "Franchise not found or inactive."}

    if owner["balance"] < amount:
        log_event(uid, fid, "AUTH_FAIL",
                  f"insufficient balance: {owner['balance']:.2f} < {amount:.2f}")
        return {
            "success": False,
            "message": (f"Insufficient balance. "
                        f"Available: ₹{owner['balance']:.2f}, Required: ₹{amount:.2f}")
        }

    # Debit / Credit
    update_ev_owner_balance(uid, owner["balance"] - amount)
    update_franchise_balance(fid, franchise["balance"] + amount)

    # Blockchain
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

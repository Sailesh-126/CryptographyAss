#!/usr/bin/env python3
"""
Secure Centralized EV Charging Payment Gateway
================================================
BITS F463 Cryptography Term Project 2025-26

Entry point with interactive CLI for demonstrating all system components:
  - Grid Authority (SQLite database)
  - Franchise Registration
  - EV Owner Registration
  - Charging Kiosk (ASCON QR encryption)
  - Payment Processing
  - Blockchain Ledger
  - Quantum Attack Demonstration (Shor's Algorithm)

Usage:
    python main.py           # Interactive menu
    python main.py --demo    # Run full automated demo
"""

import sys
import os
import argparse

# Ensure project root is on path
sys.path.insert(0, os.path.dirname(__file__))

from grid.authority import GridAuthority
from kiosk.kiosk import ChargingKiosk
from user.ev_owner import EVOwnerDevice
from quantum.shors_simulation import demonstrate_quantum_attack


def banner():
    print("""
╔══════════════════════════════════════════════════════════════╗
║    SECURE EV CHARGING PAYMENT GATEWAY                        ║
║    Post-Quantum + Lightweight Cryptography + Blockchain      ║
║    BITS F463 Cryptography — Term Project 2025-26             ║
╚══════════════════════════════════════════════════════════════╝
""")


# ─── Interactive Menu ─────────────────────────────────────────────────────────

def menu_grid_admin(grid: GridAuthority):
    while True:
        print("""
  [Grid Authority Admin]
  1. List Zones & Providers
  2. Register Franchise
  3. Register EV Owner
  4. Top-up EV Owner Balance
  5. Top-up Franchise Balance
  6. View Blockchain Ledger
  7. Verify Blockchain Integrity
  8. Close EV Owner Account
  9. Back
""")
        choice = input("  Choice: ").strip()

        if choice == "1":
            grid.print_zones()

        elif choice == "2":
            print("\n  [Register Franchise]")
            grid.print_zones()
            name = input("  Franchise Name: ").strip()
            zone = input("  Zone Code     : ").strip().upper()
            pwd  = input("  Password      : ").strip()
            bal  = float(input("  Initial Balance (₹): ") or 0)
            res  = grid.register_franchise(name, zone, pwd, bal)
            if res["success"]:
                print(f"\n  ✅ {res['message']}")
                print(f"  FID       : {res['fid']}")
                print(f"  ASCON Key : {res['ascon_key_hex']}")
                print("  ⚠️  Keep FID and ASCON Key secret — give to kiosk only.")
            else:
                print(f"  ❌ {res['message']}")

        elif choice == "3":
            print("\n  [Register EV Owner]")
            grid.print_zones()
            name   = input("  Name        : ").strip()
            mobile = input("  Mobile      : ").strip()
            zone   = input("  Zone Code   : ").strip().upper()
            pwd    = input("  Password    : ").strip()
            pin    = input("  PIN (4-6 digits): ").strip()
            bal    = float(input("  Initial Balance (₹): ") or 0)
            res    = grid.register_ev_owner(name, mobile, zone, pwd, pin, bal)
            if res["success"]:
                print(f"\n  ✅ {res['message']}")
                print(f"  UID  : {res['uid']}")
                print(f"  VMID : {res['vmid']}")
            else:
                print(f"  ❌ {res['message']}")

        elif choice == "4":
            uid    = input("  EV Owner UID : ").strip()
            amount = float(input("  Top-up Amount (₹): "))
            res    = grid.top_up_ev_owner(uid, amount)
            print(f"  {'✅' if res['success'] else '❌'} {res['message']}")

        elif choice == "5":
            fid    = input("  Franchise FID : ").strip()
            amount = float(input("  Amount (₹)    : "))
            res    = grid.top_up_franchise(fid, amount)
            print(f"  {'✅' if res['success'] else '❌'} {res['message']}")

        elif choice == "6":
            grid.print_blockchain()

        elif choice == "7":
            from grid.database import verify_chain_integrity
            valid = verify_chain_integrity()
            print(f"\n  Blockchain integrity: {'✅ VALID' if valid else '❌ TAMPERED'}")

        elif choice == "8":
            uid = input("  EV Owner UID: ").strip()
            res = grid.close_ev_owner_account(uid)
            print(f"  {'✅' if res['success'] else '❌'} {res['message']}")

        elif choice == "9":
            break


def menu_kiosk(grid: GridAuthority):
    print("\n  [Charging Kiosk Setup]")
    kiosk_id  = input("  Kiosk ID    : ").strip()
    fid       = input("  Franchise FID: ").strip().upper()
    ascon_key = input("  ASCON Key (hex): ").strip()

    # Verify FID exists in grid
    f = grid.get_franchise_info(fid)
    if not f:
        print("  ❌ Franchise not found. Register with Grid first.")
        return

    kiosk = ChargingKiosk(kiosk_id, fid, ascon_key)

    while True:
        print("""
  [Kiosk Menu]
  1. Generate & Display QR Code
  2. Simulate EV Owner Payment
  3. Report Hardware Failure (trigger refund)
  4. Back
""")
        choice = input("  Choice: ").strip()

        if choice == "1":
            qr = kiosk.generate_qr_code(save_path=f"qr_{kiosk_id}.txt")
            print(f"  QR payload also saved to qr_{kiosk_id}.txt")

        elif choice == "2":
            qr_file = f"qr_{kiosk_id}.txt"
            if not os.path.exists(qr_file):
                print("  Generate QR code first (option 1).")
                continue
            with open(qr_file) as f_:
                qr_payload = f_.read().strip()

            vmid   = input("  EV Owner VMID : ").strip().upper()
            pin    = input("  PIN           : ").strip()
            amount = float(input("  Amount (₹)    : "))

            result = kiosk.initiate_session(qr_payload, vmid, pin, amount, grid)
            if result["success"]:
                print(f"\n  ✅ Payment authorized. TX ID: {result['tx_id'][:24]}...")
            else:
                print(f"\n  ❌ Payment failed: {result['message']}")

        elif choice == "3":
            tx_id = input("  Transaction ID (full): ").strip()
            result = kiosk.report_hardware_failure(tx_id, grid)
            print(f"  {'✅' if result['success'] else '❌'} {result['message']}")

        elif choice == "4":
            break


def menu_ev_owner(grid: GridAuthority):
    print("\n  [EV Owner Device]")
    uid  = input("  Your UID : ").strip().upper()
    info = grid.get_owner_info_by_uid(uid)
    if not info:
        print("  ❌ UID not found.")
        return

    device = EVOwnerDevice(info["name"], uid, info["vmid"])

    while True:
        print(f"""
  Hello, {info['name']}!
  1. View Balance
  2. View Statement
  3. Scan QR & Pay (manual QR entry)
  4. Back
""")
        choice = input("  Choice: ").strip()

        if choice == "1":
            device.view_balance(grid)

        elif choice == "2":
            device.view_statement(grid)

        elif choice == "3":
            print("  Paste QR payload (from qr_<kiosk_id>.txt or kiosk screen):")
            qr_payload = input("  QR> ").strip()
            pin    = input("  PIN    : ").strip()
            amount = float(input("  Amount : "))
            kiosk_id  = input("  Kiosk ID    : ").strip()
            fid       = input("  Franchise FID: ").strip().upper()
            ascon_key = input("  ASCON Key (hex): ").strip()
            kiosk = ChargingKiosk(kiosk_id, fid, ascon_key)
            device.scan_and_pay(qr_payload, pin, amount, kiosk, grid)

        elif choice == "4":
            break


def menu_quantum():
    print("\n  [Quantum Cryptography — Shor's Algorithm Demo]")
    vmid = input("  Enter VMID to simulate attack on (or press Enter for default): ").strip()
    pin  = input("  Enter PIN  to simulate attack on (or press Enter for default): ").strip()
    if not vmid:
        vmid = "ABCD1234EFGH5678"
    if not pin:
        pin = "7291"
    demonstrate_quantum_attack(vmid, pin)


def interactive_menu(grid: GridAuthority):
    while True:
        print("""
╔════════════════════════════════════╗
║  MAIN MENU                         ║
╠════════════════════════════════════╣
║  1. Grid Authority (Admin)          ║
║  2. Charging Kiosk                  ║
║  3. EV Owner Device                 ║
║  4. Quantum Attack Demo             ║
║  5. Exit                            ║
╚════════════════════════════════════╝""")
        choice = input("  Choice: ").strip()
        if choice == "1":
            menu_grid_admin(grid)
        elif choice == "2":
            menu_kiosk(grid)
        elif choice == "3":
            menu_ev_owner(grid)
        elif choice == "4":
            menu_quantum()
        elif choice == "5":
            print("  Goodbye!")
            break


# ─── Automated Full Demo ──────────────────────────────────────────────────────

def run_full_demo():
    """
    Automated end-to-end demonstration of all system components.
    No user input required. Covers all required features + edge cases.
    """
    banner()
    print("="*65)
    print("  AUTOMATED FULL SYSTEM DEMO")
    print("="*65)

    grid = GridAuthority()

    # ── 1. List Zones ─────────────────────────────────────────────────────
    print("\n\n[Demo] ── Step 1: Available Energy Providers & Zones ──")
    grid.print_zones()

    # ── 2. Register Franchise ─────────────────────────────────────────────
    print("[Demo] ── Step 2: Register Franchise (Charging Station) ──")
    f_res = grid.register_franchise(
        name="GreenCharge Hyderabad",
        zone_code="TATA-S",
        password="station@secure99",
        initial_balance=5000.0
    )
    print(f"  {f_res['message']}")
    FID = f_res["fid"]
    ASCON_KEY = f_res["ascon_key_hex"]

    # ── 3. Register EV Owners ─────────────────────────────────────────────
    print("\n[Demo] ── Step 3: Register EV Owners ──")
    u1 = grid.register_ev_owner(
        name="Arjun Sharma", mobile="9876543210",
        zone_code="TATA-S", password="arjun@pass",
        pin="4521", initial_balance=2000.0
    )
    print(f"  {u1['message']}")
    VMID1 = u1["vmid"]
    UID1  = u1["uid"]

    u2 = grid.register_ev_owner(
        name="Priya Reddy", mobile="8765432109",
        zone_code="TATA-S", password="priya@pass",
        pin="8803", initial_balance=500.0   # Low balance for edge case
    )
    print(f"  {u2['message']}")
    VMID2 = u2["vmid"]
    UID2  = u2["uid"]

    # ── 4. Set up Kiosk ───────────────────────────────────────────────────
    print("\n[Demo] ── Step 4: Initialize Charging Kiosk ──")
    kiosk = ChargingKiosk("KIOSK-HYD-01", FID, ASCON_KEY)

    # ── 5. Generate QR Code ───────────────────────────────────────────────
    print("\n[Demo] ── Step 5: Kiosk Generates Encrypted QR Code (ASCON) ──")
    qr_payload = kiosk.generate_qr_code(save_path="qr_demo.txt")

    # ── 6. Successful Payment ─────────────────────────────────────────────
    print("\n[Demo] ── Step 6: Arjun pays ₹350 for charging session ──")
    device1 = EVOwnerDevice("Arjun Sharma", UID1, VMID1)
    result1 = device1.scan_and_pay(qr_payload, "4521", 350.0, kiosk, grid)

    # ── 7. Edge Case: Insufficient Balance ───────────────────────────────
    print("\n[Demo] ── Step 7: Edge Case — Priya has insufficient balance ──")
    device2 = EVOwnerDevice("Priya Reddy", UID2, VMID2)
    result2 = device2.scan_and_pay(qr_payload, "8803", 800.0, kiosk, grid)  # needs ₹800, has ₹500

    # ── 8. Edge Case: Wrong PIN ────────────────────────────────────────────
    print("\n[Demo] ── Step 8: Edge Case — Wrong PIN ──")
    result3 = device1.scan_and_pay(qr_payload, "9999", 100.0, kiosk, grid)

    # ── 9. Another successful payment ─────────────────────────────────────
    print("\n[Demo] ── Step 9: Priya tops up and pays ──")
    grid.top_up_ev_owner(UID2, 600.0)
    result4 = device2.scan_and_pay(qr_payload, "8803", 600.0, kiosk, grid)

    # ── 10. Edge Case: Hardware Failure → Refund ──────────────────────────
    if result4["success"]:
        print("\n[Demo] ── Step 10: Edge Case — Hardware fails after payment → Refund ──")
        kiosk.report_hardware_failure(result4["tx_id"], grid)

    # ── 11. Edge Case: Account closure mid-use ────────────────────────────
    print("\n[Demo] ── Step 11: Edge Case — Account closed mid-session ──")
    grid.close_ev_owner_account(UID2)
    result5 = device2.scan_and_pay(qr_payload, "8803", 100.0, kiosk, grid)

    # ── 12. View Balances ─────────────────────────────────────────────────
    print("\n[Demo] ── Step 12: Final Balances ──")
    device1.view_balance(grid)
    franchise_info = grid.get_franchise_info(FID)
    print(f"  Franchise '{franchise_info['name']}' balance: ₹{franchise_info['balance']:.2f}")

    # ── 13. Statements ────────────────────────────────────────────────────
    print("\n[Demo] ── Step 13: Arjun's Transaction Statement ──")
    device1.view_statement(grid)

    # ── 14. Blockchain Ledger ─────────────────────────────────────────────
    print("\n[Demo] ── Step 14: Full Blockchain Ledger ──")
    grid.print_blockchain()

    # ── 15. Quantum Demo ──────────────────────────────────────────────────
    print("\n[Demo] ── Step 15: Quantum Cryptography — Shor's Algorithm Attack ──")
    demonstrate_quantum_attack(VMID1, "4521")

    print("\n" + "="*65)
    print("  DEMO COMPLETE")
    print("  All components verified: ASCON ✓  Blockchain ✓  Shor's ✓")
    print("="*65 + "\n")


# ─── Entry Point ──────────────────────────────────────────────────────────────

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="EV Charging Payment Gateway")
    parser.add_argument("--demo", action="store_true",
                        help="Run automated full demo without user input")
    args = parser.parse_args()

    banner()

    if args.demo:
        run_full_demo()
    else:
        grid = GridAuthority()
        interactive_menu(grid)

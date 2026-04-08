"""
EV Owner Device
===============
Simulates the EV Owner's mobile device / app.

Responsibilities:
  - Register with the Grid Authority
  - Scan QR code from the charging kiosk
  - Submit VMID, PIN, and charging amount
  - Receive session confirmation
"""

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))

from utils.qr import parse_qr_payload


class EVOwnerDevice:
    """
    Simulates the EV Owner's device.
    After registration, the owner holds their VMID.
    """

    def __init__(self, name: str, uid: str, vmid: str):
        self.name = name
        self.uid = uid
        self.vmid = vmid
        print(f"[EV Device] Owner: {name} | VMID: {vmid}")

    def scan_and_pay(self, qr_payload: str, pin: str, amount: float,
                      kiosk, grid_authority) -> dict:
        """
        Simulate scanning a QR code and initiating payment.

        Parameters:
            qr_payload    : base64 QR string scanned from kiosk screen
            pin           : EV Owner's 4-6 digit PIN
            amount        : charging amount in ₹
            kiosk         : ChargingKiosk instance for this station
            grid_authority: GridAuthority instance

        Returns payment result dict.
        """
        print(f"\n[EV Device] {self.name} scanning QR code...")
        print(f"[EV Device] VMID: {self.vmid}, Amount: ₹{amount:.2f}")

        # Validate the QR payload is parseable
        try:
            parse_qr_payload(qr_payload)
        except Exception as e:
            return {"success": False, "message": f"Invalid QR code: {e}"}

        # Submit to kiosk
        result = kiosk.initiate_session(qr_payload, self.vmid, pin, amount, grid_authority)

        if result["success"]:
            print(f"[EV Device] ✅ Payment successful! ₹{amount:.2f} charged.")
            print(f"[EV Device]    TX ID: {result.get('tx_id','N/A')[:24]}...")
        else:
            print(f"[EV Device] ❌ Payment failed: {result['message']}")

        return result

    def view_balance(self, grid_authority) -> float:
        info = grid_authority.get_owner_info_by_uid(self.uid)
        if info:
            bal = info["balance"]
            print(f"[EV Device] Balance for {self.name}: ₹{bal:.2f}")
            return bal
        return 0.0

    def view_statement(self, grid_authority):
        blocks = grid_authority.get_user_statement(self.uid)
        if not blocks:
            print(f"[EV Device] No transactions found for {self.name}.")
            return
        import datetime
        print(f"\n{'─'*55}")
        print(f"  Statement for {self.name} ({self.vmid})")
        print(f"{'─'*55}")
        for b in blocks:
            ts = datetime.datetime.fromtimestamp(b["timestamp"]).strftime("%d %b %Y %H:%M")
            flag = " [REFUND]" if b["dispute_flag"] else ""
            print(f"  {ts}  ₹{b['amount']:>8.2f}  {b['status']}{flag}")
        print(f"{'─'*55}\n")

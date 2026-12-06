"""Initialise the JSON data files.

  python seed.py                 # demo data: admin, 3 violation types, sample users and challans
  python seed.py --minimal       # only the admin account and the violation types
  python seed.py --admin-user NAME --admin-password PASS   # choose the admin login
  python seed.py --reset         # wipe existing data first

Existing data is never overwritten unless --reset is given.
"""
import argparse
import os
from datetime import date, datetime, timedelta

import storage
from auth import hash_password
from models import new_challan_no
from payments import process_payment

VIOLATIONS = [
    {"code": "OVER_SPEEDING", "name": "Over-speeding", "fine_amount": 3000.0,
     "description": "Driving above the posted speed limit."},
    {"code": "RED_LIGHT", "name": "Red light violation", "fine_amount": 2000.0,
     "description": "Crossing a traffic signal on red."},
    {"code": "NO_HELMET", "name": "No helmet", "fine_amount": 2000.0,
     "description": "Riding a motorcycle without a helmet."},
]

USERS = [
    {"cnic": "35202-1234567-1", "full_name": "Ahmed Khan", "email": "ahmed@example.com", "phone": "03001234567",
     "address": "House 12, Street 4, Gulberg, Lahore", "password": "user123",
     "vehicles": [{"registration_no": "LEA-1234", "vehicle_type": "car", "make": "Toyota", "model": "Corolla", "color": "White"},
                  {"registration_no": "LEB-5678", "vehicle_type": "motorcycle", "make": "Honda", "model": "CD 70", "color": "Red"}]},
    {"cnic": "42101-7654321-3", "full_name": "Sara Ali", "email": "sara@example.com", "phone": "03211234567",
     "address": "Flat 3B, Clifton Block 5, Karachi", "password": "user123",
     "vehicles": [{"registration_no": "BKX-909", "vehicle_type": "car", "make": "Suzuki", "model": "Alto", "color": "Silver"}]},
    {"cnic": "61101-1122334-5", "full_name": "Bilal Hussain", "email": "", "phone": "03331234567",
     "address": "Sector G-9/2, Islamabad", "password": "user123",
     "vehicles": [{"registration_no": "ICT-4455", "vehicle_type": "motorcycle", "make": "Yamaha", "model": "YBR 125", "color": "Black"}]},
]

# (user index, vehicle, violation code, days ago, location, outcome)
CHALLANS = [
    (0, "LEA-1234", "OVER_SPEEDING", 50, "Canal Road, Lahore", "paid"),
    (0, "LEA-1234", "RED_LIGHT", 12, "Kalma Chowk, Lahore", "unpaid"),
    (0, "LEB-5678", "NO_HELMET", 45, "Mall Road, Lahore", "overdue"),
    (0, "LEB-5678", "NO_HELMET", 3, "Ferozepur Road, Lahore", "unpaid"),
    (1, "BKX-909", "RED_LIGHT", 20, "Shahrah-e-Faisal, Karachi", "paid"),
    (1, "BKX-909", "OVER_SPEEDING", 70, "Lyari Expressway, Karachi", "cancelled"),
    (2, "ICT-4455", "NO_HELMET", 8, "Jinnah Avenue, Islamabad", "unpaid"),
]


def reset():
    for name in storage.COLLECTIONS:
        path = os.path.join(storage.DATA_DIR, f"{name}.json")
        if os.path.exists(path):
            os.remove(path)


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--reset", action="store_true")
    p.add_argument("--minimal", action="store_true")
    p.add_argument("--admin-user", default="admin")
    p.add_argument("--admin-password", default="admin123")
    a = p.parse_args()

    if a.reset:
        reset()
        print("Existing data removed.")
    for name in storage.COLLECTIONS:
        if not os.path.exists(os.path.join(storage.DATA_DIR, f"{name}.json")):
            storage._write(name, {} if name == "counters" else [])

    admin = storage.find_one("admins", username=a.admin_user.lower())
    if not admin:
        admin = storage.insert("admins", {"username": a.admin_user.lower(), "full_name": "System Administrator",
                                          "password_hash": hash_password(a.admin_password)})
        print(f"Admin created: {a.admin_user} / {a.admin_password}")

    vio_ids = {}
    for v in VIOLATIONS:
        existing = storage.find_one("violations", code=v["code"])
        vio_ids[v["code"]] = existing or storage.insert("violations", dict(v))
    if a.minimal:
        return print("Done (minimal).")
    if storage.list_all("users"):
        return print("Users already exist; skipped sample users and challans. Use --reset to start over.")

    users = []
    for u in USERS:
        rec = {k: v for k, v in u.items() if k != "password"}
        rec.update(password_hash=hash_password(u["password"]), is_active=True, created_by=admin["id"])
        users.append(storage.insert("users", rec))
        print(f"User created: CNIC {u['cnic']} / {u['password']}")

    today = date.today()
    for ui, reg, code, days, loc, outcome in CHALLANS:
        vio = vio_ids[code]
        when = datetime.combine(today - timedelta(days=days), datetime.min.time()) + timedelta(hours=9 + days % 10, minutes=15)
        issued = today - timedelta(days=days)
        c = storage.insert("challans", {
            "challan_no": new_challan_no(), "user_id": users[ui]["id"], "vehicle_registration_no": reg,
            "violation_id": vio["id"], "violation_type": vio["name"], "fine_amount": vio["fine_amount"],
            "late_fee": 500.0 if outcome == "overdue" else 0.0, "location": loc,
            "description": f"Recorded by Safe City camera at {loc}.", "notes": "",
            "violation_datetime": when.isoformat(timespec="minutes"), "issued_date": issued.isoformat(),
            "due_date": (issued + timedelta(days=30)).isoformat(), "status": "cancelled" if outcome == "cancelled" else "unpaid",
            "issued_by": admin["id"], "paid_date": None, "payment_reference": None,
        })
        if outcome == "paid":
            process_payment(c, "counter", {}, "admin", admin["id"])
    print(f"{len(CHALLANS)} sample challans created.")


if __name__ == "__main__":
    main()

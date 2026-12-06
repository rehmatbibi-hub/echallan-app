"""Validation and shaping of records. Keeps password hashes out of API responses."""
import re
from datetime import date, datetime, timedelta

import storage

CNIC_RE = re.compile(r"^\d{5}-\d{7}-\d$")
REG_RE = re.compile(r"^[A-Z0-9-]{2,15}$")
STATUSES = ("unpaid", "paid", "cancelled")  # "overdue" is derived from due_date
DEFAULT_DUE_DAYS = 30


class ValidationError(Exception):
    pass


def normalize_cnic(value):
    digits = re.sub(r"\D", "", value or "")
    if len(digits) != 13:
        raise ValidationError("CNIC must have 13 digits, e.g. 35202-1234567-1.")
    return f"{digits[:5]}-{digits[5:12]}-{digits[12]}"


def normalize_reg(value):
    reg = re.sub(r"\s+", "-", (value or "").strip().upper())
    if not REG_RE.match(reg):
        raise ValidationError(f"Invalid vehicle registration number: {value!r}.")
    return reg


def _req(data, field, label=None):
    v = (data.get(field) or "").strip() if isinstance(data.get(field), str) else data.get(field)
    if v in (None, ""):
        raise ValidationError(f"{label or field.replace('_', ' ').capitalize()} is required.")
    return v


def _parse_date(value, label):
    try:
        return date.fromisoformat(str(value)[:10])
    except ValueError:
        raise ValidationError(f"{label} must be a date (YYYY-MM-DD).")


def _money(value, label):
    try:
        amount = round(float(value), 2)
    except (TypeError, ValueError):
        raise ValidationError(f"{label} must be a number.")
    if amount < 0:
        raise ValidationError(f"{label} cannot be negative.")
    return amount


# ---------- users ----------

def clean_vehicles(vehicles):
    out, seen = [], set()
    for v in vehicles or []:
        reg = normalize_reg(v.get("registration_no"))
        if reg in seen:
            raise ValidationError(f"Vehicle {reg} is listed twice.")
        seen.add(reg)
        out.append({
            "registration_no": reg,
            "vehicle_type": (v.get("vehicle_type") or "car").strip().lower(),
            "make": (v.get("make") or "").strip(),
            "model": (v.get("model") or "").strip(),
            "color": (v.get("color") or "").strip(),
        })
    return out


def check_vehicle_ownership(vehicles, user_id=None):
    """A registration number can belong to only one user."""
    regs = {v["registration_no"] for v in vehicles}
    for u in storage.list_all("users"):
        if u["id"] == user_id:
            continue
        clash = regs & {v["registration_no"] for v in u.get("vehicles", [])}
        if clash:
            raise ValidationError(f"Vehicle {', '.join(sorted(clash))} is already registered to another user.")


def clean_user(data, existing=None):
    out = {}
    if existing is None or "cnic" in data:
        out["cnic"] = normalize_cnic(_req(data, "cnic", "CNIC"))
        other = storage.find_one("users", cnic=out["cnic"])
        if other and (existing is None or other["id"] != existing["id"]):
            raise ValidationError("A user with this CNIC already exists.")
    if existing is None or "full_name" in data:
        out["full_name"] = _req(data, "full_name", "Full name")
    for f in ("email", "phone", "address"):
        if f in data or existing is None:
            out[f] = (data.get(f) or "").strip()
    if out.get("email") and not re.match(r"^[^@\s]+@[^@\s]+\.[^@\s]+$", out["email"]):
        raise ValidationError("Email address is not valid.")
    if "vehicles" in data or existing is None:
        out["vehicles"] = clean_vehicles(data.get("vehicles"))
        check_vehicle_ownership(out["vehicles"], existing and existing["id"])
    if "is_active" in data:
        out["is_active"] = bool(data["is_active"])
    return out


def validate_password(pw):
    if not pw or len(pw) < 6:
        raise ValidationError("Password must be at least 6 characters.")
    return pw


def public_user(u):
    return {k: v for k, v in u.items() if k != "password_hash"}


def public_admin(a):
    return {k: v for k, v in a.items() if k != "password_hash"}


# ---------- violations ----------

def clean_violation(data, existing=None):
    out = {}
    if existing is None or "name" in data:
        out["name"] = _req(data, "name", "Violation name")
        code = re.sub(r"[^A-Z0-9]+", "_", (data.get("code") or out["name"]).upper()).strip("_")
        other = storage.find_one("violations", code=code)
        if other and (existing is None or other["id"] != existing["id"]):
            raise ValidationError("A violation type with this code already exists.")
        out["code"] = code
    if existing is None or "fine_amount" in data:
        out["fine_amount"] = _money(_req(data, "fine_amount", "Fine amount"), "Fine amount")
    if "description" in data or existing is None:
        out["description"] = (data.get("description") or "").strip()
    return out


# ---------- challans ----------

def clean_challan(data, existing=None):
    out = {}
    if existing is None or "user_id" in data:
        user = storage.get("users", _req(data, "user_id", "User"))
        if not user:
            raise ValidationError("Selected user does not exist.")
        out["user_id"] = user["id"]
    else:
        user = storage.get("users", existing["user_id"])
    if existing is None or "vehicle_registration_no" in data:
        reg = normalize_reg(_req(data, "vehicle_registration_no", "Vehicle"))
        if reg not in {v["registration_no"] for v in user.get("vehicles", [])}:
            raise ValidationError(f"Vehicle {reg} is not registered to {user['full_name']}.")
        out["vehicle_registration_no"] = reg
    if existing is None or "violation_id" in data:
        vio = storage.get("violations", _req(data, "violation_id", "Violation type"))
        if not vio:
            raise ValidationError("Selected violation type does not exist.")
        out["violation_id"] = vio["id"]
        out["violation_type"] = vio["name"]
        # Fine defaults to the violation's fixed amount unless the admin overrides it.
        if data.get("fine_amount") in (None, ""):
            out["fine_amount"] = vio["fine_amount"]
    if data.get("fine_amount") not in (None, ""):
        out["fine_amount"] = _money(data["fine_amount"], "Fine amount")
    if "late_fee" in data or existing is None:
        out["late_fee"] = _money(data.get("late_fee") or 0, "Late fee")
    for f in ("location", "description", "notes"):
        if f in data or existing is None:
            out[f] = (data.get(f) or "").strip()
    if existing is None or "violation_datetime" in data:
        raw = _req(data, "violation_datetime", "Violation date/time")
        try:
            out["violation_datetime"] = datetime.fromisoformat(str(raw)).replace(second=0, microsecond=0).isoformat(timespec="minutes")
        except ValueError:
            raise ValidationError("Violation date/time is not valid.")
    if existing is None:
        out["issued_date"] = date.today().isoformat()
    if existing is None or "due_date" in data:
        if data.get("due_date"):
            out["due_date"] = _parse_date(data["due_date"], "Due date").isoformat()
        elif existing is None:
            out["due_date"] = (date.today() + timedelta(days=DEFAULT_DUE_DAYS)).isoformat()
    if "status" in data:
        if data["status"] not in STATUSES:
            raise ValidationError(f"Status must be one of: {', '.join(STATUSES)}.")
        out["status"] = data["status"]
    return out


def effective_status(c):
    if c.get("status") == "unpaid" and c.get("due_date", "9999") < date.today().isoformat():
        return "overdue"
    return c.get("status")


def present_challan(c):
    out = dict(c)
    out["status"] = effective_status(c)
    out["total_due"] = round(float(c.get("fine_amount", 0)) + float(c.get("late_fee", 0)), 2)
    return out


def summarize(challans):
    s = {"total_challans": len(challans), "paid": 0, "unpaid": 0, "overdue": 0, "cancelled": 0,
         "total_fined": 0.0, "total_paid": 0.0, "outstanding": 0.0}
    for c in map(present_challan, challans):
        s[c["status"]] += 1
        if c["status"] == "cancelled":
            continue
        s["total_fined"] += c["total_due"]
        if c["status"] == "paid":
            s["total_paid"] += c.get("amount_paid", c["total_due"])
        else:
            s["outstanding"] += c["total_due"]
    for k in ("total_fined", "total_paid", "outstanding"):
        s[k] = round(s[k], 2)
    return s


def new_challan_no():
    seq = storage.next_sequence(f"challan_{date.today().year}")
    return f"ECH-{date.today().year}-{seq:06d}"


def now_iso_date():
    return date.today().isoformat()

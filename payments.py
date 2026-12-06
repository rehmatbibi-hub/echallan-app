"""Simulated payment processing. No real money moves; this records a payment
and marks the challan paid. Swap `process_payment` for a real gateway later."""
import re
import secrets

import storage
from models import ValidationError, effective_status, now_iso_date, present_challan

METHODS = {"card": "Debit/Credit card", "jazzcash": "JazzCash", "easypaisa": "Easypaisa",
           "bank": "Bank transfer", "counter": "Paid at counter (recorded by admin)"}


def _validate_details(method, details):
    if method == "card":
        number = re.sub(r"\D", "", details.get("card_number", ""))
        if not 12 <= len(number) <= 19:
            raise ValidationError("Card number is not valid.")
        if not re.match(r"^\d{2}/\d{2}$", details.get("expiry", "")):
            raise ValidationError("Expiry must be MM/YY.")
        if not re.match(r"^\d{3,4}$", details.get("cvv", "")):
            raise ValidationError("CVV is not valid.")
        return {"card_last4": number[-4:]}
    if method in ("jazzcash", "easypaisa"):
        mobile = re.sub(r"\D", "", details.get("mobile", ""))
        if not re.match(r"^03\d{9}$", mobile):
            raise ValidationError("Mobile number must look like 03XXXXXXXXX.")
        return {"mobile": mobile[:4] + "*****" + mobile[-2:]}
    return {}


def process_payment(challan, method, details, paid_by_role, paid_by_id, reference=None):
    if method not in METHODS:
        raise ValidationError("Choose a valid payment method.")
    status = effective_status(challan)
    if status == "paid":
        raise ValidationError("This challan is already paid.")
    if status == "cancelled":
        raise ValidationError("This challan was cancelled and cannot be paid.")
    extra = _validate_details(method, details or {}) if paid_by_role == "user" else {}
    amount = present_challan(challan)["total_due"]
    reference = (reference or "").strip() or f"PAY-{secrets.token_hex(5).upper()}"
    payment = storage.insert("payments", {
        "challan_id": challan["id"], "challan_no": challan["challan_no"], "user_id": challan["user_id"],
        "amount": amount, "method": method, "reference": reference,
        "paid_by_role": paid_by_role, "paid_by_id": paid_by_id, **extra,
    })
    updated = storage.update("challans", challan["id"], {
        "status": "paid", "paid_date": now_iso_date(), "amount_paid": amount,
        "payment_reference": reference, "payment_method": method,
    })
    return payment, updated

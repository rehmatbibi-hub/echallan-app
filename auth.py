"""Session-based authentication and role checks."""
from functools import wraps

from flask import jsonify, session
from werkzeug.security import check_password_hash, generate_password_hash

import storage


def hash_password(password):
    return generate_password_hash(password)


def verify_password(record, password):
    return bool(record) and check_password_hash(record.get("password_hash", ""), password)


def login_session(role, record_id):
    session.clear()
    session["role"] = role
    session["id"] = record_id
    session.permanent = True


def current_account():
    """Return (role, record) for the logged-in account, or (None, None)."""
    role, rid = session.get("role"), session.get("id")
    if role == "admin":
        rec = storage.get("admins", rid)
    elif role == "user":
        rec = storage.get("users", rid)
        if rec and not rec.get("is_active", True):
            rec = None
    else:
        rec = None
    return (role, rec) if rec else (None, None)


def require_role(role):
    def decorator(fn):
        @wraps(fn)
        def wrapper(*args, **kwargs):
            r, rec = current_account()
            if not rec:
                return jsonify(error="Please log in."), 401
            if r != role:
                return jsonify(error="You do not have access to this."), 403
            return fn(rec, *args, **kwargs)
        return wrapper
    return decorator


admin_required = require_role("admin")
user_required = require_role("user")

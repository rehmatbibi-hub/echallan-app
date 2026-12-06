"""File-based JSON storage.

Each collection is one JSON file in DATA_DIR holding a list of records.
A process-wide lock serialises writes, and every write goes to a temp file
that is then atomically renamed, so a crash never leaves a half-written file.
"""
import json
import os
import tempfile
import threading
import uuid
from datetime import datetime, timezone

DATA_DIR = os.environ.get("ECHALLAN_DATA_DIR", os.path.join(os.path.dirname(os.path.abspath(__file__)), "data"))
_lock = threading.RLock()

COLLECTIONS = ("admins", "users", "challans", "violations", "payments", "counters")


def now_iso():
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def new_id():
    return uuid.uuid4().hex[:12]


def _path(name):
    if name not in COLLECTIONS:
        raise ValueError(f"Unknown collection: {name}")
    return os.path.join(DATA_DIR, f"{name}.json")


def _read(name):
    path = _path(name)
    if not os.path.exists(path):
        return {} if name == "counters" else []
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)


def _write(name, data):
    os.makedirs(DATA_DIR, exist_ok=True)
    path = _path(name)
    fd, tmp = tempfile.mkstemp(dir=DATA_DIR, prefix=f".{name}.", suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(data, f, indent=2, ensure_ascii=False)
        os.replace(tmp, path)
    except Exception:
        if os.path.exists(tmp):
            os.remove(tmp)
        raise


def list_all(name):
    with _lock:
        return _read(name)


def get(name, record_id):
    return next((r for r in list_all(name) if r.get("id") == record_id), None)


def find(name, **filters):
    return [r for r in list_all(name) if _matches(r, filters)]


def find_one(name, **filters):
    return next(iter(find(name, **filters)), None)


def _matches(record, filters):
    return all(record.get(k) == v for k, v in filters.items())


def insert(name, record):
    with _lock:
        data = _read(name)
        record.setdefault("id", new_id())
        record.setdefault("created_at", now_iso())
        data.append(record)
        _write(name, data)
        return record


def update(name, record_id, changes):
    with _lock:
        data = _read(name)
        for r in data:
            if r.get("id") == record_id:
                r.update(changes)
                r["updated_at"] = now_iso()
                _write(name, data)
                return r
        return None


def delete(name, record_id):
    with _lock:
        data = _read(name)
        kept = [r for r in data if r.get("id") != record_id]
        if len(kept) == len(data):
            return False
        _write(name, kept)
        return True


def delete_where(name, **filters):
    with _lock:
        data = _read(name)
        kept = [r for r in data if not _matches(r, filters)]
        _write(name, kept)
        return len(data) - len(kept)


def next_sequence(key):
    """Return the next integer in a named counter (used for challan numbers)."""
    with _lock:
        counters = _read("counters")
        counters[key] = counters.get(key, 0) + 1
        _write("counters", counters)
        return counters[key]

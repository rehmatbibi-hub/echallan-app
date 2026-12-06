# E-Challan Management System

A small web app for traffic fines (e-challans). Admins create citizen accounts, register their vehicles and issue challans. Citizens log in with their CNIC to see their challans, totals and payment history, and pay online (simulated).

- **Frontend:** plain HTML, CSS and JavaScript (no frameworks, no build step)
- **Backend:** Python 3.10+ with Flask
- **Database:** JSON files in `data/` (no database server)

## Quick start

```bash
python -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\activate
pip install -r requirements.txt
python seed.py                     # creates data/*.json with demo data
python app.py                      # open http://127.0.0.1:5000
```

Demo logins created by `seed.py`:

| Role | Login | Password |
|---|---|---|
| Admin | username `admin` | `admin123` |
| Citizen | CNIC `35202-1234567-1` (Ahmed Khan, 2 vehicles) | `user123` |
| Citizen | CNIC `42101-7654321-3` (Sara Ali) | `user123` |
| Citizen | CNIC `61101-1122334-5` (Bilal Hussain) | `user123` |

For a clean start with only an admin and the violation types:
`python seed.py --reset --minimal --admin-user admin --admin-password "<strong password>"`

Run the tests with `python -m unittest discover tests`.

## Features

**Citizen**
- Summary cards: number of challans, outstanding amount, unpaid/overdue count, total paid, total fined
- Challan list filtered by status and vehicle, with full details (violation, location, date, fine, late fee, due date)
- Pay online by card, JazzCash, Easypaisa or bank transfer (simulated) and get a payment reference
- Payment history, profile, vehicles with per-vehicle outstanding amount, change password

**Admin**
- Dashboard: users, vehicles, challans, amount collected and outstanding, challans by violation
- Users: create, edit, deactivate, delete (deleting a user also deletes their challans and payments), manage multiple vehicles per user
- Challans: issue, edit, cancel, mark paid at the counter, delete, search and filter
- Violation types with fixed fines (seeded: Over-speeding PKR 3,000, Red light violation PKR 2,000, No helmet PKR 2,000), editable
- Payments log, admin accounts, change password

## Data model

All amounts are in PKR. Each file in `data/` holds a JSON list.

**admins.json:** `id, username, full_name, password_hash, created_at`

**users.json** (citizens): `id, cnic (login ID, 12345-1234567-1), full_name, email, phone, address, password_hash, is_active, vehicles[], created_by, created_at, updated_at`
- vehicle: `registration_no, vehicle_type, make, model, color` (a registration number belongs to one user only)

**violations.json:** `id, code, name, fine_amount, description`

**challans.json:** `id, challan_no (ECH-2026-000001), user_id, vehicle_registration_no, violation_id, violation_type, description, location, violation_datetime, issued_date, due_date, fine_amount, late_fee, status (unpaid | paid | cancelled), paid_date, amount_paid, payment_method, payment_reference, issued_by, notes`
- `overdue` is not stored: an unpaid challan past its due date is reported as overdue.
- total due = fine_amount + late_fee

**payments.json:** `id, challan_id, challan_no, user_id, amount, method, reference, paid_by_role, paid_by_id, card_last4 | mobile (masked), created_at`. Full card numbers and CVVs are never stored.

## API

All endpoints take and return JSON. Login sets a session cookie.

| Method | Path | Who | Purpose |
|---|---|---|---|
| POST | `/api/auth/login` | anyone | `{role:"user", cnic, password}` or `{role:"admin", username, password}` |
| POST | `/api/auth/logout` | anyone | |
| GET | `/api/auth/me` | logged in | current account |
| GET | `/api/me/profile`, `/api/me/summary` | citizen | profile, totals |
| GET | `/api/me/challans?status=&vehicle=` | citizen | own challans |
| GET | `/api/me/challans/<id>` | citizen | challan + payments |
| POST | `/api/me/challans/<id>/pay` | citizen | `{method, details}` |
| GET | `/api/me/payments`, `/api/me/payment-methods` | citizen | |
| PUT | `/api/me/password` | citizen | `{current_password, new_password}` |
| GET | `/api/admin/stats` | admin | dashboard numbers |
| GET/POST | `/api/admin/users` (`?q=`) | admin | list/search, create |
| GET/PUT/DELETE | `/api/admin/users/<id>` | admin | |
| GET/POST | `/api/admin/challans` (`?q=&status=&user_id=&violation_id=`) | admin | |
| GET/PUT/DELETE | `/api/admin/challans/<id>` | admin | |
| POST | `/api/admin/challans/<id>/pay` | admin | `{method, reference}` |
| GET/POST, PUT/DELETE | `/api/admin/violations`, `/api/admin/violations/<id>` | admin | |
| GET | `/api/admin/payments` | admin | |
| GET/POST, DELETE | `/api/admin/admins`, `/api/admin/admins/<id>` | admin | |
| PUT | `/api/admin/password` | admin | |

## Project layout

```
app.py              Flask app, page routes, error handlers
auth.py             password hashing, sessions, role decorators
storage.py          JSON file storage (locked, atomic writes)
models.py           validation, status/summary calculations
payments.py         simulated payment processing
routes/             auth_routes.py, user_routes.py, admin_routes.py
static/             index.html (login), user.html, admin.html, css/, js/
seed.py             creates admin, violation types and demo data
tests/test_api.py   API tests
data/               JSON database (git-ignored)
```

## Hosting

GitHub Pages only serves static files, so it cannot run the Python backend. Keep the code on GitHub and deploy it to a Python host:

- **PythonAnywhere** (recommended for JSON storage): its disk is persistent, so `data/*.json` survives restarts. Clone the repo, create a virtualenv, `pip install -r requirements.txt`, run `python seed.py`, and point the WSGI file at `from app import app as application`.
- **Render / Railway:** connect the GitHub repo and use the `Procfile` start command. On free tiers the disk is wiped on every deploy or restart, so attach a persistent disk and set `ECHALLAN_DATA_DIR` to its path.

Settings (environment variables):
- `SECRET_KEY`: session signing key. If unset, one is generated in `data/.secret_key`.
- `ECHALLAN_DATA_DIR`: where the JSON files live (default `./data`).
- `SESSION_COOKIE_SECURE=1`: set when serving over HTTPS.
- `PORT`, `HOST`, `FLASK_DEBUG=1` for local runs.

Run with **one** worker process (`-w 1`, threads are fine). The file lock is per process, so several worker processes could overwrite each other's writes. That is the main limit of JSON storage; move to SQLite or Postgres if traffic grows.

## Notes and limits

- Payments are simulated. To take real payments, replace `process_payment` in `payments.py` with a gateway such as 1LINK/PayPro, JazzCash or Easypaisa.
- Citizens cannot sign themselves up. An admin creates every account and shares the initial password.

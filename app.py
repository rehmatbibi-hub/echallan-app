"""E-Challan Management System: Flask entry point.

Run:  python app.py        (http://127.0.0.1:5000)
"""
import os
import secrets
from datetime import timedelta

from flask import Flask, jsonify, redirect, send_from_directory

import storage
from models import ValidationError
from routes import admin_routes, auth_routes, user_routes

BASE = os.path.dirname(os.path.abspath(__file__))
STATIC = os.path.join(BASE, "static")


def _secret_key():
    """Use SECRET_KEY from the environment, else a key stored beside the data."""
    if os.environ.get("SECRET_KEY"):
        return os.environ["SECRET_KEY"]
    path = os.path.join(storage.DATA_DIR, ".secret_key")
    os.makedirs(storage.DATA_DIR, exist_ok=True)
    if not os.path.exists(path):
        with open(path, "w") as f:
            f.write(secrets.token_hex(32))
    with open(path) as f:
        return f.read().strip()


def create_app():
    app = Flask(__name__, static_folder=STATIC, static_url_path="/static")
    app.config.update(
        SECRET_KEY=_secret_key(),
        SESSION_COOKIE_HTTPONLY=True,
        SESSION_COOKIE_SAMESITE="Lax",
        SESSION_COOKIE_SECURE=os.environ.get("SESSION_COOKIE_SECURE") == "1",
        PERMANENT_SESSION_LIFETIME=timedelta(hours=8),
    )
    for mod in (auth_routes, user_routes, admin_routes):
        app.register_blueprint(mod.bp)

    @app.errorhandler(ValidationError)
    def _validation(e):
        return jsonify(error=str(e)), 400

    @app.errorhandler(404)
    def _404(e):
        return jsonify(error="Not found."), 404

    @app.errorhandler(405)
    def _405(e):
        return jsonify(error="Method not allowed."), 405

    @app.get("/")
    def index():
        return send_from_directory(STATIC, "index.html")

    @app.get("/user")
    def user_page():
        return send_from_directory(STATIC, "user.html")

    @app.get("/admin")
    def admin_page():
        return send_from_directory(STATIC, "admin.html")

    @app.get("/login")
    def login_page():
        return redirect("/")

    return app


app = create_app()

if __name__ == "__main__":
    port = int(os.environ.get("PORT", 5000))
    app.run(host=os.environ.get("HOST", "127.0.0.1"), port=port, debug=os.environ.get("FLASK_DEBUG") == "1")

"""Stateless, fictional-data demo for Vercel. Never opens the local budget database."""
import base64
import binascii
import hashlib
import hmac
import os
import re
import tempfile
from pathlib import Path
from urllib.parse import urlsplit
from flask import Flask, jsonify, render_template, request

MAX_DB = 512 * 1024
MAX_TOKEN = ((MAX_DB + 2) // 3) * 4 + 65
ALLOWED = {
    "GET": {"/api/dashboard", "/api/export", "/api/backup", "/api/import/template"},
    "POST": {"/api/transactions", "/api/budgets", "/api/goals", "/api/demo",
             "/api/recurring", "/api/recurring/post", "/api/import", "/api/import/preview",
             "/api/reset-demo"},
    "PUT": set(),
    "DELETE": {"/api/budgets"},
}
ITEM = re.compile(r"/api/(transactions|goals|recurring)/[1-9][0-9]{0,15}\Z")


def sign_snapshot(raw, secret):
    body = base64.b64encode(raw).decode("ascii")
    tag = hmac.new(secret, b"budgetly-demo-v1:" + body.encode("ascii"), hashlib.sha256).hexdigest()
    return body + "." + tag


def verify_snapshot(token, secret):
    if not isinstance(token, str) or len(token) > MAX_TOKEN:
        raise ValueError("Demo state is invalid. Reset the demo to continue.")
    try:
        body, tag = token.rsplit(".", 1)
        expected = hmac.new(secret, b"budgetly-demo-v1:" + body.encode("ascii"), hashlib.sha256).hexdigest()
        if not hmac.compare_digest(expected, tag):
            raise ValueError
        raw = base64.b64decode(body, validate=True)
        if not 0 < len(raw) <= MAX_DB or not raw.startswith(b"SQLite format 3\x00"):
            raise ValueError
        return raw
    except (ValueError, UnicodeError, binascii.Error, TypeError):
        raise ValueError("Demo state is invalid or has expired. Reset the demo to continue.") from None


def create_public_demo(core_factory, categories, config=None):
    app = Flask(__name__, static_folder="public/static", static_url_path="/static")
    app.config.update(MAX_CONTENT_LENGTH=3 * 1024 * 1024,
                      DEMO_SECRET=os.getenv("BUDGETLY_DEMO_SECRET", ""))
    if config:
        app.config.update(config)

    @app.after_request
    def headers(response):
        response.headers["Cache-Control"] = "no-store"
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["Referrer-Policy"] = "no-referrer"
        response.headers["X-Frame-Options"] = "DENY"
        return response

    @app.errorhandler(413)
    def too_large(_error):
        return jsonify(error="Demo request too large. Try a smaller fictional CSV or reset the demo."), 413

    @app.get("/")
    def home():
        return render_template("index.html", categories=categories, public_demo=True)

    @app.post("/demo-api")
    def dispatch():
        secret = app.config["DEMO_SECRET"]
        if not isinstance(secret, str) or len(secret) < 32:
            return jsonify(error="Demo not configured. Set BUDGETLY_DEMO_SECRET in Vercel and redeploy."), 503
        secret = secret.encode("utf-8")
        body = request.get_json(silent=True)
        if not isinstance(body, dict):
            return jsonify(error="Expected a JSON demo request."), 400
        method, path = body.get("method"), body.get("path")
        if not isinstance(method, str) or method not in ALLOWED or not isinstance(path, str) or len(path) > 3000:
            return jsonify(error="Invalid demo operation."), 400
        try:
            parsed = urlsplit(path)
        except ValueError:
            return jsonify(error="Invalid demo operation."), 400
        if (parsed.scheme or parsed.netloc or parsed.fragment or
                (parsed.path not in ALLOWED[method] and not (method in {"PUT", "DELETE"} and ITEM.fullmatch(parsed.path)))):
            return jsonify(error="Invalid demo operation."), 400

        # Reset discards only the requesting browser's fictional snapshot.
        # Start with a brand-new schema without seeding any sample records.
        # An expired or invalid prior token must not prevent recovery.
        if method == "POST" and parsed.path == "/api/reset-demo":
            with tempfile.TemporaryDirectory(prefix="budgetly-reset-") as folder:
                db_path = Path(folder) / "demo.db"
                core_factory({"DATABASE": str(db_path), "TESTING": False})
                raw = db_path.read_bytes()
                if len(raw) > MAX_DB:
                    return jsonify(error="Could not initialize an empty demo."), 500
                return jsonify(data={"ok": True}, snapshot=sign_snapshot(raw, secret))

        token = body.get("snapshot")
        try:
            previous = None if token is None else verify_snapshot(token, secret)
        except ValueError as exc:
            return jsonify(error=str(exc)), 400

        # Every invocation starts from a fresh temporary file, even on a cold start.
        # Only server-signed snapshots are ever loaded; raw user SQLite uploads are forbidden.
        with tempfile.TemporaryDirectory(prefix="budgetly-demo-") as folder:
            db_path = Path(folder) / "demo.db"
            if previous is not None:
                db_path.write_bytes(previous)
            core = core_factory({"DATABASE": str(db_path), "TESTING": False})
            with core.test_client() as client:
                if previous is None:
                    seed = client.post("/api/demo")
                    if seed.status_code != 200:
                        return jsonify(error="Unable to initialize demo."), 500
                args = {}
                if body.get("body") is not None:
                    args["json"] = body["body"]
                result = client.open(path, method=method, **args)
                if result.status_code >= 400:
                    info = result.get_json(silent=True)
                    error = info.get("error") if isinstance(info, dict) else None
                    return jsonify(error=error or "Demo operation failed."), result.status_code
                if result.is_json:
                    output = {"data": result.get_json()}
                else:
                    binary = result.get_data()
                    if len(binary) > MAX_DB * 2:
                        return jsonify(error="Download too large for this public demo."), 413
                    output = {"download": base64.b64encode(binary).decode("ascii"),
                              "mime": result.mimetype,
                              "filename": {"/api/export": "budgetly-demo.csv",
                                           "/api/import/template": "budgetly-template.csv",
                                           "/api/backup": "budgetly-demo.db"}.get(parsed.path, "download")}
            raw = db_path.read_bytes()
            if len(raw) > MAX_DB:
                return jsonify(error="Demo storage limit reached. Your previous state is unchanged; delete records or reset the demo."), 413
            # Returning the existing snapshot for read-only requests avoids unnecessary changes.
            output["snapshot"] = token if previous is not None and method == "GET" else sign_snapshot(raw, secret)
            return jsonify(output)

    return app

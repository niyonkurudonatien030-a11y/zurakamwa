"""AmataShield application factory.   Run:  python run.py"""
import logging
from pathlib import Path

from flask import Flask, g, jsonify, request, send_from_directory
from werkzeug.exceptions import HTTPException

from .common import ApiError
from .config import load_config
from .database import close_db, get_db, init_db
from .security import check_csrf, load_user
from .services import mailer

VERSION = "1.2.0"


def mailer_ready(c):
    return bool(c.get("TESTING") or (c.get("SMTP_HOST") and c.get("MAIL_FROM")))


def load_sample_if_empty(cfg):
    """LOAD_SAMPLE_DATA=1 (or DEMO_DATA=1, the name used by the first deployment) fills an EMPTY database with the
    fictional demo users and listings. Useful on Render's free plan, where the disk is wiped at every restart.
    The demo staff password is public, so the demo staff account is switched off on servers. Never use with real users."""
    if not cfg.get("LOAD_SAMPLE_DATA"):
        return
    import sqlite3
    from .database import connect
    con = connect(cfg["DATABASE_PATH"])
    try:
        if con.execute("SELECT COUNT(*) FROM users").fetchone()[0] == 0:
            try:
                with open(Path(cfg["SCHEMA_PATH"]).parent / "sample_data.sql", encoding="utf-8") as fh:
                    con.executescript(fh.read())
                con.execute("UPDATE users SET is_active=0, account_status='suspended', username=NULL WHERE public_id='U-DEMO0001'")
                logging.warning("Empty database: fictional demo data loaded (demo staff account switched off)")
            except (sqlite3.IntegrityError, sqlite3.OperationalError) as exc:   # another worker did it first
                logging.info("Demo data skipped: %s", exc)
    finally:
        con.close()


def bootstrap_admin_phone(cfg):
    """First deployment used ADMIN_PHONE / ADMIN_PASSWORD. Version 1.2 turns them into the owner STAFF account:
    sign in at /staff.html with the name "admin" and ADMIN_PASSWORD; you are then asked for a new 12-character
    password and to set up an authenticator app."""
    phone_raw, password = cfg.get("ADMIN_PHONE"), cfg.get("ADMIN_PASSWORD")
    if not phone_raw or not password:
        return
    import sqlite3
    from .common import ApiError, check_password_strength, iso, new_public_id, normalise_phone
    from .database import connect
    from .security import hash_password
    try:
        phone = normalise_phone(phone_raw)
        check_password_strength(password)
    except ApiError as exc:
        logging.error("ADMIN_PHONE / ADMIN_PASSWORD ignored: %s", exc.message)
        return
    con = connect(cfg["DATABASE_PATH"])
    try:
        row = con.execute("SELECT * FROM users WHERE phone=?", (phone,)).fetchone()
        name_taken = con.execute("SELECT 1 FROM users WHERE username='admin'").fetchone()
        if row:
            if row["role"] == "admin" and not row["username"] and not name_taken:
                con.execute("UPDATE users SET username='admin', staff_role=COALESCE(staff_role,'owner') WHERE id=?", (row["id"],))
            return
        ts = iso()
        try:
            con.execute("INSERT INTO users (public_id, full_name, phone, password_hash, role, staff_role, username, must_change_password, "
                        "is_verified, consent_at, created_at, updated_at) VALUES (?,?,?,?,'admin','owner',?,1,1,?,?,?)",
                        (new_public_id("U"), cfg.get("ADMIN_NAME") or "System Administrator", phone, hash_password(password),
                         None if name_taken else "admin", ts, ts, ts))
            logging.warning("Owner staff account created from ADMIN_PHONE (staff name: admin)")
        except sqlite3.IntegrityError:
            pass
    finally:
        con.close()


def bootstrap_owner(cfg):
    """Render's free plan has no shell, so the first owner account can be created from environment variables
    (STAFF_OWNER_USERNAME / STAFF_OWNER_PASSWORD / STAFF_OWNER_EMAIL). Nothing happens if it already exists."""
    username, password = cfg.get("STAFF_OWNER_USERNAME"), cfg.get("STAFF_OWNER_PASSWORD")
    if not username or not password:
        return
    from .common import check_staff_password, iso, new_public_id
    from .database import connect
    from .security import hash_password
    try:
        check_staff_password(password)
    except Exception:
        logging.error("STAFF_OWNER_PASSWORD is too weak; owner account not created")
        return
    con = connect(cfg["DATABASE_PATH"])
    try:
        if con.execute("SELECT 1 FROM users WHERE username=?", (username.lower(),)).fetchone():
            return
        ts = iso()
        con.execute("INSERT INTO users (public_id, full_name, phone, email, password_hash, role, staff_role, username, "
                    "consent_at, created_at, updated_at, is_verified) VALUES (?,?,?,?,?,'admin','owner',?,?,?,?,1)",
                    (new_public_id("U"), "Owner", f"staff:{username.lower()}", cfg.get("STAFF_OWNER_EMAIL") or None,
                     hash_password(password), username.lower(), ts, ts, ts))
        logging.warning("Owner staff account '%s' created from environment variables", username)
    finally:
        con.close()


def create_app(overrides=None):
    cfg = load_config(overrides)
    app = Flask(__name__, static_folder=None)
    app.config.update(cfg)
    Path(cfg["DATA_DIR"]).mkdir(parents=True, exist_ok=True)
    Path(cfg["EVIDENCE_DIR"]).mkdir(parents=True, exist_ok=True)
    Path(cfg["DOCS_DIR"]).mkdir(parents=True, exist_ok=True)
    init_db(cfg["DATABASE_PATH"], cfg["SCHEMA_PATH"])
    load_sample_if_empty(cfg)
    bootstrap_owner(cfg)
    bootstrap_admin_phone(cfg)
    if cfg.get("ON_RENDER") and not cfg.get("STORAGE_PERSISTENT"):
        logging.warning("TEMPORARY STORAGE: the database and uploads are lost on every redeploy or restart. "
                        "Attach a persistent disk and set STORAGE_PERSISTENT=1 for real use.")
    if cfg.get("TRUST_PROXY"):
        # Render (and most hosts) put a proxy in front of the app: use the real visitor IP for login throttling
        from werkzeug.middleware.proxy_fix import ProxyFix
        app.wsgi_app = ProxyFix(app.wsgi_app, x_for=1, x_proto=1, x_host=1)
    app.teardown_appcontext(close_db)

    from .routes import (account, admin, ai, assistant, auth, community, dashboard, disputes, listings, payments,
                         staff, subscriptions, transactions)
    for module in (auth, account, listings, transactions, payments, disputes, ai, dashboard, admin, staff, community,
                   subscriptions, assistant):
        app.register_blueprint(module.bp)

    @app.before_request
    def guard():
        if not request.path.startswith("/api/"):
            return
        check_csrf()
        db = get_db()
        if request.method not in ("GET", "HEAD", "OPTIONS") and not request.path.endswith("/eta"):
            db.execute("BEGIN IMMEDIATE")   # (/eta opens its own short write after the slow Google call)  # one writer at a time; everything below commits or rolls back together
        load_user()

    @app.after_request
    def finish(resp):
        db = g.get("db")
        committed = resp.status_code < 400
        if db is not None and db.in_transaction:
            db.execute("COMMIT" if committed else "ROLLBACK")
        mailer.flush(committed)
        resp.headers["X-Content-Type-Options"] = "nosniff"
        resp.headers["X-Frame-Options"] = "DENY"
        resp.headers["Referrer-Policy"] = "same-origin"
        if app.config["SESSION_COOKIE_SECURE"]:
            resp.headers["Strict-Transport-Security"] = "max-age=15552000"
        resp.headers["Permissions-Policy"] = "camera=(self), geolocation=(self), microphone=()"
        if not request.path.startswith("/api/"):
            resp.headers["Content-Security-Policy"] = (
                "default-src 'self'; img-src 'self' data: blob:; media-src 'self' blob:; "
                "script-src 'self'; style-src 'self'; connect-src 'self'; frame-ancestors 'none'")
        elif resp.mimetype == "application/json":
            resp.headers["Cache-Control"] = "no-store"
        return resp

    @app.errorhandler(ApiError)
    def api_error(e):
        return jsonify({"error": e.message, "code": e.code}), e.status

    @app.errorhandler(HTTPException)
    def http_error(e):
        if request.path.startswith("/api/"):
            msg = "File is too large" if e.code == 413 else e.description
            return jsonify({"error": msg}), e.code
        return e

    @app.errorhandler(Exception)
    def unexpected(e):
        logging.exception("Unhandled error")
        return jsonify({"error": "Something went wrong on the server. Please try again."}), 500

    @app.get("/api/health")
    def health():
        import sqlite3
        from .database import connect
        try:
            con = connect(app.config["DATABASE_PATH"])
            con.execute("SELECT 1 FROM users LIMIT 1")
            con.close()
            db_ok = True
        except sqlite3.Error:
            db_ok = False
        return jsonify({"status": "ok" if db_ok else "database-error", "service": "AmataShield", "version": VERSION,
                        "storage": "persistent" if app.config.get("STORAGE_PERSISTENT") else "temporary",
                        "demo_data": bool(app.config.get("LOAD_SAMPLE_DATA")), "gemini": bool(app.config["GEMINI_API_KEY"]),
                        "google_maps": bool(app.config["GOOGLE_MAPS_API_KEY"]),
                        "email": mailer_ready(app.config)}), (200 if db_ok else 500)

    @app.get("/api/public/config")
    def public_config():
        c = app.config
        return jsonify({"version": VERSION, "policy_version": c["POLICY_VERSION"], "policy_date": c["POLICY_DATE"],
                        "email_enabled": mailer_ready(c), "support_whatsapp": c["SUPPORT_WHATSAPP"],
                        "contact_email": c["CONTACT_EMAIL"], "contact_phone": c["CONTACT_PHONE"],
                        "profile_photos": c["PROFILE_PHOTOS_ENABLED"], "booking_hold_seconds": c["BOOKING_HOLD_SECONDS"],
                        "ai_enabled": bool(c["GEMINI_API_KEY"])})

    # ---- frontend ----
    frontend = Path(cfg["FRONTEND_DIR"])

    @app.get("/")
    def home():
        return send_from_directory(frontend, "index.html")

    @app.get("/<name>.html")
    def page(name):
        return send_from_directory(frontend, f"{name}.html")

    @app.get("/<folder>/<path:filename>")
    def assets(folder, filename):
        if folder not in ("css", "js", "assets"):
            raise ApiError("Not found", 404)
        return send_from_directory(frontend / folder, filename)

    return app

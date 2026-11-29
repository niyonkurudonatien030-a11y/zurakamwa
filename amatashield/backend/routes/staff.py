"""Staff console API: hidden sign-in with a one-time code, staff accounts, user care, verification documents,
WhatsApp password resets, reports, enforcement, appeals and feedback. Every decision is written to the audit log."""
import secrets
import time
from pathlib import Path
from urllib.parse import quote

from flask import Blueprint, current_app, g, jsonify, request, send_file, session

from .. import audit
from ..common import ApiError, check_email, field, iso, json_body, new_public_id, now
from ..database import get_db
from ..security import hash_password, throttle_check, throttle_clear, throttle_fail, verify_password
from ..services import mailer, moderation, otp
from ..services.notifier import notify
from ..staff import STAFF_LABEL, STAFF_ROLES, can, staff_required
from .account import doc_json

bp = Blueprint("staff", __name__, url_prefix="/api/staff")
PENDING_SECONDS = 300


# =============================== sign-in ===============================
def _pending_user(db):
    p = session.get("staff_pending")
    if not p or time.time() - p.get("t", 0) > PENDING_SECONDS:
        session.pop("staff_pending", None)
        raise ApiError("Your sign-in step expired. Start again with your name and password.", 401, "STAFF_RESTART")
    u = db.execute("SELECT * FROM users WHERE id=? AND role='admin' AND is_active=1", (p["uid"],)).fetchone()
    if not u:
        raise ApiError("Account not available", 401, "STAFF_RESTART")
    return u


@bp.post("/login")
def login():
    db, d = get_db(), json_body()
    username = field(d, "username", maxlen=60).lower()
    key = ("staff", username, request.remote_addr)
    throttle_check(current_app.config, key)
    u = db.execute("SELECT * FROM users WHERE username=? AND role='admin' AND is_active=1", (username,)).fetchone()
    if not u or not verify_password(u["password_hash"], str(d.get("password") or "")):
        throttle_fail(key)
        raise ApiError("Wrong name or password", 401)
    session.clear()
    session["staff_pending"] = {"uid": u["id"], "t": time.time()}
    methods = []
    if u["totp_secret"]:
        methods.append("totp")
    if u["email"] and mailer.enabled():
        methods.append("email")
    if not u["totp_secret"]:
        secret = u["totp_pending"] or otp.new_totp_secret()
        db.execute("UPDATE users SET totp_pending=? WHERE id=?", (secret, u["id"]))
        return jsonify({"step": "enroll", "secret": secret, "otpauth_uri": otp.otpauth_uri(secret, username),
                        "methods": methods})
    return jsonify({"step": "otp", "methods": methods})


@bp.post("/otp/email")
def send_email_code():
    db = get_db()
    u = _pending_user(db)
    if not u["email"] or not mailer.enabled():
        raise ApiError("No email is set for this staff account (or email is not configured).", 409)
    code = otp.issue(db, u["id"], "staff_login", "email", u["email"])
    mailer.queue(u["email"], "AmataShield staff sign-in code",
                 f"Your staff sign-in code is {code}. It works for {otp.CODE_MINUTES} minutes. "
                 "If you did not try to sign in, tell the owner at once.")
    return jsonify({"ok": True})


@bp.post("/verify")
def verify():
    db, d = get_db(), json_body()
    u = _pending_user(db)
    method = field(d, "method", choices=("totp", "email"))
    code = str(d.get("code") or "")
    key = ("staff-otp", u["id"])
    throttle_check(current_app.config, key)
    if method == "totp":
        secret = u["totp_secret"] or u["totp_pending"]
        if not otp.totp_ok(secret, code):
            throttle_fail(key)
            raise ApiError("Wrong code. Check the time on your phone is correct.", 400, "CODE_WRONG")
        if not u["totp_secret"]:
            db.execute("UPDATE users SET totp_secret=?, totp_pending=NULL WHERE id=?", (secret, u["id"]))
            audit.log(db, "STAFF_TOTP_ENROLLED", u["id"], None, {})
    else:
        otp.check(db, u["id"], "staff_login", code)
    throttle_clear(key)
    session.clear()
    session["uid"] = u["id"]
    session["staff"] = True
    session.permanent = False   # staff sessions end when the browser closes
    db.execute("UPDATE users SET last_seen_at=? WHERE id=?", (iso(), u["id"]))
    audit.log(db, "STAFF_SIGNED_IN", u["id"], None, {"method": method})
    return jsonify({"ok": True, "must_change_password": bool(u["must_change_password"])})


# =============================== staff accounts ===============================
def _staff_json(u):
    return {"id": u["public_id"], "username": u["username"], "full_name": u["full_name"], "staff_role": u["staff_role"],
            "role_label": STAFF_LABEL.get(u["staff_role"], u["staff_role"]), "email": u["email"],
            "is_active": bool(u["is_active"]), "totp_enabled": bool(u["totp_secret"]), "last_seen_at": u["last_seen_at"]}


def _temp_password():
    alphabet = "abcdefghjkmnpqrstuvwxyzABCDEFGHJKLMNPQRSTUVWXYZ23456789"
    return "".join(secrets.choice(alphabet) for _ in range(12)) + "#7a"


@bp.get("/members")
@staff_required("staff.manage")
def members():
    return jsonify([_staff_json(u) for u in get_db().execute("SELECT * FROM users WHERE role='admin' ORDER BY id")])


@bp.post("/members")
@staff_required("staff.manage")
def add_member():
    db, d = get_db(), json_body()
    username = field(d, "username", maxlen=40).lower()
    if not username.replace(".", "").replace("_", "").isalnum() or len(username) < 3:
        raise ApiError("Use 3-40 letters, numbers, dots or underscores for the name", 422)
    role = field(d, "staff_role", choices=STAFF_ROLES)
    if role == "owner" and not can(g.user, "*"):
        raise ApiError("Only the owner can create another owner", 403)
    if db.execute("SELECT 1 FROM users WHERE username=?", (username,)).fetchone():
        raise ApiError("This name is already used", 409)
    email = field(d, "email", required=False, maxlen=120)
    email = check_email(email) if email else None
    temp = _temp_password()
    ts = iso()
    db.execute("INSERT INTO users (public_id, full_name, phone, email, password_hash, role, staff_role, username, "
               "must_change_password, consent_at, created_at, updated_at, is_verified) VALUES (?,?,?,?,?,'admin',?,?,1,?,?,?,1)",
               (new_public_id("U"), field(d, "full_name", maxlen=100), f"staff:{username}", email, hash_password(temp),
                role, username, ts, ts, ts))
    audit.log(db, "STAFF_CREATED", g.user["id"], None, {"username": username, "staff_role": role})
    return jsonify({"username": username, "temporary_password": temp,
                    "message": "Give this temporary password privately. The person must change it and set up the "
                               "authenticator app at first sign-in."}), 201


def _member(db, pid):
    u = db.execute("SELECT * FROM users WHERE public_id=? AND role='admin'", (pid,)).fetchone()
    if not u:
        raise ApiError("Staff member not found", 404)
    if u["staff_role"] == "owner" and not can(g.user, "*"):
        raise ApiError("Only the owner can change an owner account", 403)
    return u


@bp.post("/members/<pid>/reset")
@staff_required("staff.manage")
def reset_member(pid):
    db = get_db()
    u = _member(db, pid)
    temp = _temp_password()
    db.execute("UPDATE users SET password_hash=?, must_change_password=1, totp_secret=NULL, totp_pending=NULL, updated_at=? "
               "WHERE id=?", (hash_password(temp), iso(), u["id"]))
    audit.log(db, "STAFF_RESET", g.user["id"], None, {"username": u["username"]})
    return jsonify({"temporary_password": temp})


@bp.post("/members/<pid>/<action>")
@staff_required("staff.manage")
def member_active(pid, action):
    if action not in ("deactivate", "activate"):
        raise ApiError("Unknown action", 404)
    db = get_db()
    u = _member(db, pid)
    if u["id"] == g.user["id"]:
        raise ApiError("You cannot change your own staff account here", 409)
    on = action == "activate"
    db.execute("UPDATE users SET is_active=?, account_status=?, updated_at=? WHERE id=?",
               (1 if on else 0, "active" if on else "suspended", iso(), u["id"]))
    audit.log(db, "STAFF_" + action.upper(), g.user["id"], None, {"username": u["username"]})
    return jsonify({"ok": True})


# =============================== users ===============================
def _user(db, pid):
    u = db.execute("SELECT * FROM users WHERE public_id=? AND role!='admin'", (pid,)).fetchone()
    if not u:
        raise ApiError("User not found", 404)
    return u


@bp.get("/users")
@staff_required("users.view")
def users():
    db = get_db()
    q, status = request.args.get("q", "").strip(), request.args.get("status", "").strip()
    sql = ("SELECT u.*, (SELECT COUNT(*) FROM verification_docs v WHERE v.user_id=u.id AND v.status='PENDING') AS docs_pending "
           "FROM users u WHERE u.role!='admin'")
    args = []
    if q:
        sql += " AND (u.full_name LIKE ? OR u.phone LIKE ? OR u.business_name LIKE ?)"
        args += [f"%{q}%"] * 3
    if status:
        sql += " AND u.account_status=?"
        args.append(status)
    return jsonify([{"public_id": u["public_id"], "full_name": u["full_name"], "phone": u["phone"], "role": u["role"],
                     "district": u["district"], "account_kind": u["account_kind"], "is_verified": bool(u["is_verified"]),
                     "account_status": u["account_status"], "strikes": u["strikes"], "suspended_until": u["suspended_until"],
                     "docs_pending": u["docs_pending"], "created_at": u["created_at"], "last_seen_at": u["last_seen_at"]}
                    for u in db.execute(sql + " ORDER BY u.id DESC LIMIT 300", args)])


@bp.get("/users/<pid>")
@staff_required("users.view")
def user_detail(pid):
    db = get_db()
    u = _user(db, pid)
    show_numbers = can(g.user, "docs.review")
    mods = [dict(r) for r in db.execute(
        "SELECT m.action, m.category, m.strike, m.until, m.internal_note, m.created_at, s.full_name AS by_staff "
        "FROM moderation_actions m LEFT JOIN users s ON s.id=m.by_staff WHERE m.user_id=? ORDER BY m.id DESC", (u["id"],))]
    rating = db.execute("SELECT COUNT(*) n, AVG(stars) a FROM deal_feedback WHERE to_user_id=?", (u["id"],)).fetchone()
    reports = [dict(r) for r in db.execute(
        "SELECT public_id AS id, category, status, description, created_at FROM reports WHERE target_user_id=? ORDER BY id DESC",
        (u["id"],))]
    return jsonify({"public_id": u["public_id"], "full_name": u["full_name"], "phone": u["phone"], "email": u["email"],
                    "role": u["role"], "account_kind": u["account_kind"], "business_name": u["business_name"],
                    "district": u["district"], "is_verified": bool(u["is_verified"]), "account_status": u["account_status"],
                    "suspended_until": u["suspended_until"], "status_category": u["status_category"], "strikes": u["strikes"],
                    "documents": [doc_json(r, show_numbers) for r in db.execute(
                        "SELECT * FROM verification_docs WHERE user_id=? ORDER BY id DESC", (u["id"],))],
                    "moderation": mods, "reports_against": reports,
                    "rating": {"count": rating["n"], "average": round(rating["a"], 2) if rating["a"] else None},
                    "created_at": u["created_at"], "last_seen_at": u["last_seen_at"]})


@bp.post("/users/<pid>/moderate")
@staff_required()
def moderate(pid):
    db, d = get_db(), json_body()
    u = _user(db, pid)
    action = field(d, "action", choices=("WARNING", "SUSPENSION", "BAN", "REINSTATE"))
    need = {"WARNING": "moderate.warn", "SUSPENSION": "moderate.suspend", "BAN": "moderate.ban",
            "REINSTATE": "moderate.suspend"}[action]
    if not can(g.user, need):
        raise ApiError("Your staff role is not allowed to do this", 403)
    strike = field(d, "strike", "bool", required=False, default=False)
    if strike and not can(g.user, "moderate.suspend"):
        raise ApiError("Your staff role cannot give strikes", 403)
    out = moderation.apply(db, g.user, u, action, field(d, "category", required=action != "REINSTATE", default="conduct"),
                           field(d, "note", required=action in ("SUSPENSION", "BAN"), maxlen=1000),
                           field(d, "days", "int", required=False, min=1, max=365), strike)
    return jsonify(out)


# =============================== verification documents ===============================
@bp.get("/docs")
@staff_required("docs.review")
def docs():
    status = request.args.get("status", "PENDING")
    return jsonify([{**doc_json(r, True), "user": r["public_id_u"], "user_name": r["full_name"], "account_kind": r["account_kind"],
                     "role": r["role"]} for r in get_db().execute(
        "SELECT v.*, u.public_id AS public_id_u, u.full_name, u.account_kind, u.role FROM verification_docs v "
        "JOIN users u ON u.id=v.user_id WHERE v.status=? ORDER BY v.id", (status,))])


@bp.get("/docs/<pid>/file")
@staff_required("docs.review")
def doc_file(pid):
    r = get_db().execute("SELECT * FROM verification_docs WHERE public_id=?", (pid,)).fetchone()
    if not r:
        raise ApiError("Document not found", 404)
    audit.log(get_db(), "VERIFICATION_DOC_VIEWED", g.user["id"], None, {"doc": pid})
    return send_file(Path(current_app.config["DOCS_DIR"]) / r["stored_filename"], mimetype=r["mime_type"], max_age=0)


@bp.post("/docs/<pid>/review")
@staff_required("docs.review")
def review_doc(pid):
    db, d = get_db(), json_body()
    r = db.execute("SELECT * FROM verification_docs WHERE public_id=?", (pid,)).fetchone()
    if not r:
        raise ApiError("Document not found", 404)
    approve = field(d, "approve", "bool")
    note = field(d, "note", required=not approve, maxlen=300)
    db.execute("UPDATE verification_docs SET status=?, review_note=?, reviewed_by=?, reviewed_at=? WHERE id=?",
               ("APPROVED" if approve else "REJECTED", note, g.user["id"], iso(), r["id"]))
    if approve:
        db.execute("UPDATE users SET is_verified=1, updated_at=? WHERE id=?", (iso(), r["user_id"]))
        notify(db, r["user_id"], "Your document was approved. Your account now shows the Verified badge.", "#/me")
    else:
        notify(db, r["user_id"], f"Your document was not accepted: {note}. Please upload a clearer or different document.", "#/me")
    audit.log(db, "VERIFICATION_DOC_" + ("APPROVED" if approve else "REJECTED"), g.user["id"], None, {"doc": pid})
    return jsonify({"ok": True})


# =============================== WhatsApp password resets ===============================
@bp.get("/resets")
@staff_required("resets.handle")
def resets():
    return jsonify([{"id": r["public_id"], "status": r["status"], "user": r["upid"], "full_name": r["full_name"],
                     "phone": r["phone"], "role": r["role"], "created_at": r["created_at"]} for r in get_db().execute(
        "SELECT r.*, u.public_id AS upid, u.full_name, u.phone, u.role FROM reset_requests r JOIN users u ON u.id=r.user_id "
        "WHERE r.status IN ('PENDING','CODE_SENT') ORDER BY r.id")])


@bp.post("/resets/<pid>/code")
@staff_required("resets.handle")
def reset_code(pid):
    """Make a fresh code and a WhatsApp link that opens the staff member's WhatsApp with the message ready.
    Check that the request is genuine (for example call the number) before sending."""
    db = get_db()
    r = db.execute("SELECT r.*, u.phone FROM reset_requests r JOIN users u ON u.id=r.user_id WHERE r.public_id=?", (pid,)).fetchone()
    if not r or r["status"] not in ("PENDING", "CODE_SENT"):
        raise ApiError("Request not found or already closed", 404)
    code = otp.issue(db, r["user_id"], "reset", "whatsapp")
    db.execute("UPDATE reset_requests SET status='CODE_SENT', handled_by=?, handled_at=? WHERE id=?", (g.user["id"], iso(), r["id"]))
    audit.log(db, "PASSWORD_RESET_CODE_ISSUED", g.user["id"], None, {"request": pid, "channel": "whatsapp"})
    text = (f"AmataShield: your password reset code is {code}. It works for {otp.CODE_MINUTES} minutes. "
            "Never share it with anyone.")
    digits = r["phone"].lstrip("+")
    return jsonify({"code": code, "whatsapp_url": f"https://wa.me/{digits}?text={quote(text)}", "minutes": otp.CODE_MINUTES})


@bp.post("/resets/<pid>/close")
@staff_required("resets.handle")
def reset_close(pid):
    db = get_db()
    cur = db.execute("UPDATE reset_requests SET status='CLOSED', handled_by=?, handled_at=? WHERE public_id=?",
                     (g.user["id"], iso(), pid))
    if not cur.rowcount:
        raise ApiError("Request not found", 404)
    return jsonify({"ok": True})


# =============================== reports ===============================
@bp.get("/reports")
@staff_required("reports.view")
def reports():
    status = request.args.get("status", "OPEN")
    return jsonify([{"id": r["public_id"], "category": r["category"], "description": r["description"], "status": r["status"],
                     "reporter": r["reporter"], "target": r["target_pid"], "target_name": r["target_name"],
                     "target_strikes": r["strikes"], "transaction_id": r["tx"], "listing_id": r["lst"],
                     "decision_note": r["decision_note"], "created_at": r["created_at"]} for r in get_db().execute(
        "SELECT r.*, a.full_name AS reporter, b.public_id AS target_pid, b.full_name AS target_name, b.strikes, "
        "t.public_id AS tx, l.public_id AS lst FROM reports r JOIN users a ON a.id=r.reporter_id JOIN users b ON b.id=r.target_user_id "
        "LEFT JOIN transactions t ON t.id=r.transaction_id LEFT JOIN listings l ON l.id=r.listing_id "
        "WHERE r.status=? ORDER BY r.id", (status,))])


@bp.post("/reports/<pid>/decide")
@staff_required("reports.decide")
def decide_report(pid):
    """Uphold (optionally with an enforcement action and a strike) or dismiss a report."""
    db, d = get_db(), json_body()
    r = db.execute("SELECT * FROM reports WHERE public_id=?", (pid,)).fetchone()
    if not r or r["status"] != "OPEN":
        raise ApiError("Report not found or already decided", 404)
    uphold = field(d, "uphold", "bool")
    note = field(d, "note", maxlen=1000)
    db.execute("UPDATE reports SET status=?, decision_note=?, decided_by=?, decided_at=? WHERE id=?",
               ("UPHELD" if uphold else "DISMISSED", note, g.user["id"], iso(), r["id"]))
    result = None
    action = field(d, "action", required=False, choices=("WARNING", "SUSPENSION", "BAN"))
    if uphold and action:
        target = db.execute("SELECT * FROM users WHERE id=?", (r["target_user_id"],)).fetchone()
        result = moderation.apply(db, g.user, target, action, field(d, "category", required=False, default="conduct"),
                                  note, field(d, "days", "int", required=False, min=1, max=365),
                                  field(d, "strike", "bool", required=False, default=True), r["id"])
    notify(db, r["reporter_id"], f"Your report {pid} was reviewed. Thank you for helping keep AmataShield honest.", "#/help")
    audit.log(db, "REPORT_" + ("UPHELD" if uphold else "DISMISSED"), g.user["id"], r["transaction_id"], {"report": pid})
    return jsonify({"ok": True, "enforcement": result})


# =============================== appeals ===============================
@bp.get("/appeals")
@staff_required("appeals.view")
def appeals():
    status = request.args.get("status", "OPEN")
    return jsonify([{"id": a["public_id"], "message": a["message"], "status": a["status"], "user": a["upid"],
                     "full_name": a["full_name"], "account_status": a["account_status"], "category": a["status_category"],
                     "strikes": a["strikes"], "decision_note": a["decision_note"], "created_at": a["created_at"]}
                    for a in get_db().execute(
        "SELECT a.*, u.public_id AS upid, u.full_name, u.account_status, u.status_category, u.strikes FROM appeals a "
        "JOIN users u ON u.id=a.user_id WHERE a.status=? ORDER BY a.id", (status,))])


@bp.post("/appeals/<pid>/decide")
@staff_required("appeals.decide")
def decide_appeal(pid):
    db, d = get_db(), json_body()
    a = db.execute("SELECT * FROM appeals WHERE public_id=?", (pid,)).fetchone()
    if not a or a["status"] != "OPEN":
        raise ApiError("Appeal not found or already decided", 404)
    accept = field(d, "accept", "bool")
    note = field(d, "note", maxlen=1000)
    db.execute("UPDATE appeals SET status=?, decision_note=?, decided_by=?, decided_at=? WHERE id=?",
               ("ACCEPTED" if accept else "REJECTED", note, g.user["id"], iso(), a["id"]))
    u = db.execute("SELECT * FROM users WHERE id=?", (a["user_id"],)).fetchone()
    if accept:
        moderation.apply(db, g.user, u, "REINSTATE", u["status_category"] or "conduct", "Appeal accepted: " + note)
        db.execute("UPDATE users SET strikes=MAX(strikes-1,0) WHERE id=?", (u["id"],))
    audit.log(db, "APPEAL_" + ("ACCEPTED" if accept else "REJECTED"), g.user["id"], None, {"appeal": pid})
    return jsonify({"ok": True})


# =============================== website feedback and claims ===============================
@bp.get("/feedback")
@staff_required("feedback.view")
def feedback():
    db = get_db()
    status = request.args.get("status", "")
    kinds = ("bug",) if g.user["staff_role"] == "it_admin" else None
    sql = ("SELECT f.*, u.full_name, u.public_id AS upid FROM site_feedback f LEFT JOIN users u ON u.id=f.user_id WHERE 1=1")
    args = []
    if status:
        sql += " AND f.status=?"
        args.append(status)
    if kinds:
        sql += " AND f.kind IN (%s)" % ",".join("?" * len(kinds))
        args += list(kinds)
    rows = [{"id": r["public_id"], "kind": r["kind"], "stars": r["stars"], "message": r["message"], "status": r["status"],
             "staff_note": r["staff_note"], "user": r["upid"], "full_name": r["full_name"], "created_at": r["created_at"]}
            for r in db.execute(sql + " ORDER BY f.id DESC LIMIT 300", args)]
    avg = db.execute("SELECT COUNT(*) n, AVG(stars) a FROM site_feedback WHERE stars IS NOT NULL").fetchone()
    return jsonify({"items": rows, "site_rating": {"count": avg["n"], "average": round(avg["a"], 2) if avg["a"] else None}})


@bp.post("/feedback/<pid>")
@staff_required("feedback.handle")
def handle_feedback(pid):
    db, d = get_db(), json_body()
    r = db.execute("SELECT * FROM site_feedback WHERE public_id=?", (pid,)).fetchone()
    if not r:
        raise ApiError("Feedback not found", 404)
    status = field(d, "status", choices=("NEW", "IN_PROGRESS", "CLOSED"))
    note = field(d, "staff_note", required=False, maxlen=1000)
    db.execute("UPDATE site_feedback SET status=?, staff_note=COALESCE(?, staff_note), handled_by=?, updated_at=? WHERE id=?",
               (status, note, g.user["id"], iso(), r["id"]))
    if note and r["user_id"]:
        notify(db, r["user_id"], f"Reply from AmataShield about your {r['kind']}: {note}", "#/help")
    return jsonify({"ok": True})


# =============================== overview ===============================
@bp.get("/overview")
@staff_required()
def overview():
    db, u = get_db(), g.user
    q = lambda sql: db.execute(sql).fetchone()[0]  # noqa: E731
    out = {"staff_role": u["staff_role"], "role_label": STAFF_LABEL.get(u["staff_role"]), "counts": {}}
    c = out["counts"]
    if can(u, "users.view"):
        c["users"] = q("SELECT COUNT(*) FROM users WHERE role!='admin'")
        c["suspended_or_banned"] = q("SELECT COUNT(*) FROM users WHERE account_status IN ('suspended','banned')")
    if can(u, "docs.review"):
        c["documents_to_review"] = q("SELECT COUNT(*) FROM verification_docs WHERE status='PENDING'")
    if can(u, "resets.handle"):
        c["password_resets"] = q("SELECT COUNT(*) FROM reset_requests WHERE status IN ('PENDING','CODE_SENT')")
    if can(u, "reports.view"):
        c["open_reports"] = q("SELECT COUNT(*) FROM reports WHERE status='OPEN'")
    if can(u, "appeals.view"):
        c["open_appeals"] = q("SELECT COUNT(*) FROM appeals WHERE status='OPEN'")
    if can(u, "feedback.view"):
        c["new_feedback"] = q("SELECT COUNT(*) FROM site_feedback WHERE status='NEW'")
    if can(u, "subs.review"):
        c["subscription_proofs"] = q("SELECT COUNT(*) FROM subscriptions WHERE status='PENDING'")
    if can(u, "deals.view"):
        c["deals"] = q("SELECT COUNT(*) FROM transactions")
        c["open_disputes"] = q("SELECT COUNT(*) FROM disputes WHERE status='OPEN'")
    if can(u, "system"):
        cfg = current_app.config
        out["system"] = {"version": "1.2.0", "email_configured": bool(cfg["SMTP_HOST"] and cfg["MAIL_FROM"]),
                         "gemini_configured": bool(cfg["GEMINI_API_KEY"]), "maps_configured": bool(cfg["GOOGLE_MAPS_API_KEY"]),
                         "secure_cookies": bool(cfg["SESSION_COOKIE_SECURE"]), "retention_enabled": cfg["RETENTION_ENABLED"],
                         "profile_photos": cfg["PROFILE_PHOTOS_ENABLED"], "data_dir": str(cfg["DATA_DIR"]),
                         "server_time": iso(now())}
    return jsonify(out)

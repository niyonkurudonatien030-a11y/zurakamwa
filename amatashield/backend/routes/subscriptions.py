"""Pilot subscriptions without any payment integration.

The owner creates plans (name, who it is for, price, period, where to pay). Everything in AmataShield stays free
during the pilot; a plan is optional. A user pays outside the app (MoMo or bank), uploads the proof and the
reference, and a staff member checks their own statement and accepts it. Accepting sets a "paid until" date.
"""
from datetime import timedelta
from pathlib import Path

from flask import Blueprint, current_app, g, jsonify, request, send_file

from .. import audit
from ..common import ApiError, field, iso, json_body, new_public_id, now, parse_iso
from ..database import get_db
from ..security import login_required
from ..services.notifier import notify, notify_staff
from ..staff import staff_required
from .account import _save_private

bp = Blueprint("subscriptions", __name__, url_prefix="/api")


def plan_json(p):
    return {"id": p["public_id"], "name": p["name"], "audience": p["audience"], "price_rwf": p["price_rwf"],
            "period_days": p["period_days"], "description": p["description"], "pay_to": p["pay_to"], "is_active": bool(p["is_active"])}


def sub_json(s):
    return {"id": s["public_id"], "plan": s["plan_name"], "status": s["status"], "amount_rwf": s["amount_rwf"],
            "payment_reference": s["payment_reference"], "paid_until": s["paid_until"], "decision_note": s["decision_note"],
            "created_at": s["created_at"]}


@bp.get("/plans")
@login_required()
def plans():
    return jsonify([plan_json(p) for p in get_db().execute("SELECT * FROM plans WHERE is_active=1 ORDER BY price_rwf")])


@bp.get("/subscriptions/mine")
@login_required()
def mine():
    return jsonify([sub_json(s) for s in get_db().execute(
        "SELECT s.*, p.name AS plan_name FROM subscriptions s JOIN plans p ON p.id=s.plan_id WHERE s.user_id=? ORDER BY s.id DESC",
        (g.user["id"],))])


@bp.post("/subscriptions")
@login_required()
def request_subscription():
    db, u = get_db(), g.user
    if u["role"] == "admin":
        raise ApiError("Staff accounts do not subscribe", 409)
    p = db.execute("SELECT * FROM plans WHERE public_id=? AND is_active=1", (field(request.form, "plan_id", maxlen=20),)).fetchone()
    if not p:
        raise ApiError("Plan not found", 404)
    if db.execute("SELECT 1 FROM subscriptions WHERE user_id=? AND status='PENDING'", (u["id"],)).fetchone():
        raise ApiError("You already have a payment proof waiting for review", 409)
    ref = field(request.form, "payment_reference", maxlen=80)
    amount = field(request.form, "amount_rwf", "int", min=0, max=10_000_000)
    f = request.files.get("file")
    if not f:
        raise ApiError("Attach a screenshot or photo of the payment message or receipt", 422)
    name, mime, _ = _save_private(f, "proof")
    pid = new_public_id("S")
    db.execute("INSERT INTO subscriptions (public_id, user_id, plan_id, amount_rwf, payment_reference, proof_filename, proof_mime, created_at) "
               "VALUES (?,?,?,?,?,?,?,?)", (pid, u["id"], p["id"], amount, ref, name, mime, iso()))
    audit.log(db, "SUBSCRIPTION_PROOF_SENT", u["id"], None, {"subscription": pid, "plan": p["public_id"], "amount": amount})
    notify_staff(db, "subs.review", f"New subscription payment proof {pid} ({amount} RWF).", "#/staff/subs")
    return jsonify({"id": pid, "status": "PENDING"}), 201


# ---------------- staff ----------------
@bp.get("/staff/plans")
@staff_required()
def all_plans():
    return jsonify([plan_json(p) for p in get_db().execute("SELECT * FROM plans ORDER BY id")])


@bp.post("/staff/plans")
@staff_required("plans.manage")
def create_plan():
    db, d = get_db(), json_body()
    pid = new_public_id("P")
    db.execute("INSERT INTO plans (public_id, name, audience, price_rwf, period_days, description, pay_to, created_by, created_at) "
               "VALUES (?,?,?,?,?,?,?,?,?)",
               (pid, field(d, "name", maxlen=60), field(d, "audience", required=False, maxlen=120),
                field(d, "price_rwf", "int", min=0, max=10_000_000), field(d, "period_days", "int", min=1, max=730),
                field(d, "description", required=False, maxlen=600), field(d, "pay_to", required=False, maxlen=160),
                g.user["id"], iso()))
    audit.log(db, "PLAN_CREATED", g.user["id"], None, {"plan": pid})
    return jsonify({"id": pid}), 201


@bp.post("/staff/plans/<pid>/toggle")
@staff_required("plans.manage")
def toggle_plan(pid):
    db = get_db()
    cur = db.execute("UPDATE plans SET is_active=1-is_active WHERE public_id=?", (pid,))
    if not cur.rowcount:
        raise ApiError("Plan not found", 404)
    audit.log(db, "PLAN_TOGGLED", g.user["id"], None, {"plan": pid})
    return jsonify({"ok": True})


@bp.get("/staff/subscriptions")
@staff_required("subs.review")
def pending():
    status = request.args.get("status", "PENDING")
    return jsonify([{**sub_json(s), "user": s["upid"], "full_name": s["full_name"], "phone": s["phone"],
                     "price_rwf": s["price_rwf"]} for s in get_db().execute(
        "SELECT s.*, p.name AS plan_name, p.price_rwf, u.public_id AS upid, u.full_name, u.phone FROM subscriptions s "
        "JOIN plans p ON p.id=s.plan_id JOIN users u ON u.id=s.user_id WHERE s.status=? ORDER BY s.id", (status,))])


@bp.get("/staff/subscriptions/<pid>/proof")
@staff_required("subs.review")
def proof(pid):
    s = get_db().execute("SELECT * FROM subscriptions WHERE public_id=?", (pid,)).fetchone()
    if not s or not s["proof_filename"]:
        raise ApiError("Not found", 404)
    return send_file(Path(current_app.config["DOCS_DIR"]) / s["proof_filename"], mimetype=s["proof_mime"], max_age=0)


@bp.post("/staff/subscriptions/<pid>/decide")
@staff_required("subs.review")
def decide(pid):
    db, d = get_db(), json_body()
    s = db.execute("SELECT s.*, p.period_days, p.name FROM subscriptions s JOIN plans p ON p.id=s.plan_id WHERE s.public_id=?",
                   (pid,)).fetchone()
    if not s or s["status"] != "PENDING":
        raise ApiError("Not found or already decided", 404)
    accept = field(d, "accept", "bool")
    note = field(d, "note", required=not accept, maxlen=300)
    paid_until = None
    if accept:
        last = db.execute("SELECT MAX(paid_until) m FROM subscriptions WHERE user_id=? AND status='ACTIVE'", (s["user_id"],)).fetchone()["m"]
        start = max(now(), parse_iso(last)) if last else now()
        paid_until = iso(start + timedelta(days=s["period_days"]))
    db.execute("UPDATE subscriptions SET status=?, paid_until=?, decision_note=?, decided_by=?, decided_at=? WHERE id=?",
               ("ACTIVE" if accept else "REJECTED", paid_until, note, g.user["id"], iso(), s["id"]))
    notify(db, s["user_id"], (f"Your payment for '{s['name']}' was accepted. Active until {paid_until[:10]}." if accept else
                              f"Your payment proof for '{s['name']}' was not accepted: {note}"), "#/subscription")
    audit.log(db, "SUBSCRIPTION_" + ("ACCEPTED" if accept else "REJECTED"), g.user["id"], None, {"subscription": pid})
    return jsonify({"ok": True, "paid_until": paid_until})

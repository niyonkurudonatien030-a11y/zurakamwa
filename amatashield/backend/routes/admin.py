"""Older admin endpoints kept for compatibility; they now follow staff permissions (see backend/staff.py)."""
from flask import Blueprint, g, jsonify, request

from .. import audit
from ..common import ApiError, iso
from ..database import get_db
from ..services import moderation
from ..staff import staff_required

bp = Blueprint("admin", __name__, url_prefix="/api/admin")


@bp.get("/users")
@staff_required("users.view")
def users():
    q = request.args.get("q", "").strip()
    sql, args = ("SELECT public_id, full_name, phone, role, district, is_verified, is_active, account_status, strikes, "
                 "created_at FROM users WHERE role!='admin'"), []
    if q:
        sql += " AND (full_name LIKE ? OR phone LIKE ?)"
        args += [f"%{q}%", f"%{q}%"]
    return jsonify([dict(r) for r in get_db().execute(sql + " ORDER BY id DESC LIMIT 200", args)])


def _target(pid):
    u = get_db().execute("SELECT * FROM users WHERE public_id=? AND role!='admin'", (pid,)).fetchone()
    if not u:
        raise ApiError("User not found", 404)
    return u


@bp.post("/users/<pid>/verify")
@staff_required("users.verify")
def verify(pid):
    """Verification needs an approved identity or legal document (owner's rule, 29 Nov 2026)."""
    db, u = get_db(), _target(pid)
    if not db.execute("SELECT 1 FROM verification_docs WHERE user_id=? AND status='APPROVED'", (u["id"],)).fetchone():
        raise ApiError("This user has no approved document yet. Review their document first.", 409, "NO_DOCUMENT")
    db.execute("UPDATE users SET is_verified=1, updated_at=? WHERE id=?", (iso(), u["id"]))
    audit.log(db, "USER_VERIFIED", g.user["id"], None, {"user": pid})
    return jsonify({"ok": True})


@bp.post("/users/<pid>/deactivate")
@staff_required("moderate.suspend")
def deactivate(pid):
    """Suspension without an end date, recorded as a Code of Conduct matter. Use /api/staff/users/<id>/moderate
    for warnings, timed suspensions, strikes and bans."""
    moderation.apply(get_db(), g.user, _target(pid), "SUSPENSION", "conduct", "Deactivated by staff", 365)
    return jsonify({"ok": True})


@bp.post("/users/<pid>/activate")
@staff_required("moderate.suspend")
def activate(pid):
    moderation.apply(get_db(), g.user, _target(pid), "REINSTATE", "conduct", "Activated by staff")
    return jsonify({"ok": True})


@bp.get("/audit/verify")
@staff_required("audit")
def audit_verify():
    return jsonify(audit.verify_chain(get_db()))

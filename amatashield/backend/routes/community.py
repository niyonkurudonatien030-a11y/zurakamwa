"""Trust between users: follow people, public profiles with ratings, feedback after a deal, feedback about the
website, reports about fake users or scams, appeals against a suspension, and removing one-sided deals."""
from flask import Blueprint, current_app, g, jsonify, request

from .. import audit
from ..common import ApiError, field, iso, json_body, new_public_id, normalise_phone
from ..database import get_db
from ..security import login_required, throttle_check, throttle_fail, verify_password
from ..services import transactions as T
from ..services.notifier import notify, notify_staff

bp = Blueprint("community", __name__, url_prefix="/api")


def _public_user(db, pid):
    u = db.execute("SELECT * FROM users WHERE public_id=? AND role!='admin' AND account_status='active'", (pid,)).fetchone()
    if not u:
        raise ApiError("User not found", 404)
    return u


def rating_of(db, user_id):
    r = db.execute("SELECT COUNT(*) n, AVG(stars) a FROM deal_feedback WHERE to_user_id=?", (user_id,)).fetchone()
    return {"count": r["n"], "average": round(r["a"], 1) if r["a"] else None}


# ---------------- profiles and following ----------------
@bp.get("/users/<pid>/profile")
@login_required()
def profile(pid):
    db = get_db()
    u = _public_user(db, pid)
    me = g.user["id"]
    comments = [{"stars": r["stars"], "comment": r["comment"], "from_role": r["role"], "created_at": r["created_at"]}
                for r in db.execute("SELECT f.stars, f.comment, f.created_at, a.role FROM deal_feedback f JOIN users a "
                                    "ON a.id=f.from_user_id WHERE f.to_user_id=? AND f.comment IS NOT NULL "
                                    "ORDER BY f.id DESC LIMIT 8", (u["id"],))]
    listings = [{"id": r["public_id"], "listing_type": r["listing_type"], "litres_remaining": r["litres_remaining"],
                 "price_per_litre": r["price_per_litre"], "location_name": r["location_name"], "district": r["district"]}
                for r in db.execute("SELECT * FROM listings WHERE owner_id=? AND status='OPEN' ORDER BY id DESC LIMIT 10", (u["id"],))]
    return jsonify({
        "id": u["public_id"], "full_name": u["full_name"], "role": u["role"], "business_name": u["business_name"],
        "district": u["district"], "account_kind": u["account_kind"], "is_verified": bool(u["is_verified"]),
        "member_since": u["created_at"][:10], "has_photo": bool(u["photo_filename"]) and current_app.config["PROFILE_PHOTOS_ENABLED"],
        "rating": rating_of(db, u["id"]), "comments": comments, "open_listings": listings,
        "followers": db.execute("SELECT COUNT(*) FROM follows WHERE followee_id=?", (u["id"],)).fetchone()[0],
        "completed_deals": db.execute("SELECT COUNT(*) FROM transactions WHERE status='COMPLETED' AND (seller_id=? OR buyer_id=?)",
                                      (u["id"], u["id"])).fetchone()[0],
        "i_follow": bool(db.execute("SELECT 1 FROM follows WHERE follower_id=? AND followee_id=?", (me, u["id"])).fetchone()),
        "is_me": u["id"] == me})


@bp.post("/users/<pid>/follow")
@login_required()
def follow(pid):
    db = get_db()
    u = _public_user(db, pid)
    if u["id"] == g.user["id"]:
        raise ApiError("You cannot follow yourself", 409)
    db.execute("INSERT OR IGNORE INTO follows (follower_id, followee_id, created_at) VALUES (?,?,?)", (g.user["id"], u["id"], iso()))
    return jsonify({"ok": True, "following": True})


@bp.delete("/users/<pid>/follow")
@login_required()
def unfollow(pid):
    db = get_db()
    u = db.execute("SELECT id FROM users WHERE public_id=?", (pid,)).fetchone()
    if u:
        db.execute("DELETE FROM follows WHERE follower_id=? AND followee_id=?", (g.user["id"], u["id"]))
    return jsonify({"ok": True, "following": False})


@bp.get("/users/me/following")
@login_required()
def following():
    db = get_db()
    return jsonify([{"id": r["public_id"], "full_name": r["full_name"], "role": r["role"], "district": r["district"],
                     "is_verified": bool(r["is_verified"])} for r in db.execute(
        "SELECT u.* FROM follows f JOIN users u ON u.id=f.followee_id WHERE f.follower_id=? AND u.account_status='active' "
        "ORDER BY u.full_name", (g.user["id"],))])


def notify_followers(db, owner, listing):
    """Called when a listing is posted: everyone who follows the owner gets a notification."""
    kind = "milk for sale" if listing["listing_type"] == "SELL" else "a buy request"
    where = f" in {listing['district']}" if listing["district"] else ""
    msg = (f"{owner['full_name']} posted {kind}: {listing['litres_total']:g} L at {listing['price_per_litre']} RWF/L{where}.")
    for r in db.execute("SELECT follower_id FROM follows f JOIN users u ON u.id=f.follower_id "
                        "WHERE f.followee_id=? AND u.account_status='active'", (owner["id"],)).fetchall():
        notify(db, r["follower_id"], msg, f"#/listing/{listing['public_id']}")


# ---------------- feedback after a deal ----------------
FEEDBACK_STATES = ("DELIVERED", "ACCEPTED", "COMPLETED", "DISPUTED")


def _participants(db, tx):
    ids = {tx["seller_id"]: "seller", tx["buyer_id"]: "buyer"}
    job = T.get_job(db, tx["id"])
    if job and job["assigned_driver_id"] and job["status"] in ("ACCEPTED", "COMPLETED"):
        ids[job["assigned_driver_id"]] = "driver"
    return ids


@bp.get("/transactions/<pid>/feedback")
@login_required()
def deal_feedback(pid):
    db = get_db()
    tx, rel = T.require_access(db, pid, g.user)
    people = _participants(db, tx)
    given = {r["to_user_id"] for r in db.execute("SELECT to_user_id FROM deal_feedback WHERE transaction_id=? AND from_user_id=?",
                                                 (tx["id"], g.user["id"]))}
    can_rate = g.user["id"] in people and tx["status"] in FEEDBACK_STATES
    targets = []
    for uid, role in people.items():
        if uid == g.user["id"]:
            continue
        u = db.execute("SELECT public_id, full_name FROM users WHERE id=?", (uid,)).fetchone()
        targets.append({"user": u["public_id"], "full_name": u["full_name"], "role": role, "rated": uid in given,
                        "can_rate": can_rate and uid not in given})
    items = [{"from": r["fname"], "to": r["tname"], "stars": r["stars"], "comment": r["comment"], "created_at": r["created_at"]}
             for r in db.execute("SELECT f.*, a.full_name fname, b.full_name tname FROM deal_feedback f JOIN users a ON a.id=f.from_user_id "
                                 "JOIN users b ON b.id=f.to_user_id WHERE f.transaction_id=? ORDER BY f.id", (tx["id"],))]
    return jsonify({"targets": targets, "items": items})


@bp.post("/transactions/<pid>/feedback")
@login_required()
def give_feedback(pid):
    db, d = get_db(), json_body()
    tx, rel = T.require_access(db, pid, g.user)
    people = _participants(db, tx)
    if g.user["id"] not in people:
        raise ApiError("Only the people in this deal can give feedback", 403)
    if tx["status"] not in FEEDBACK_STATES:
        raise ApiError("You can give feedback after the milk was delivered", 409)
    target = db.execute("SELECT id, public_id FROM users WHERE public_id=?", (field(d, "to_user", maxlen=20),)).fetchone()
    if not target or target["id"] not in people or target["id"] == g.user["id"]:
        raise ApiError("Choose another person from this deal", 422)
    if db.execute("SELECT 1 FROM deal_feedback WHERE transaction_id=? AND from_user_id=? AND to_user_id=?",
                  (tx["id"], g.user["id"], target["id"])).fetchone():
        raise ApiError("You already gave feedback to this person for this deal", 409)
    stars = field(d, "stars", "int", min=1, max=5)
    db.execute("INSERT INTO deal_feedback (transaction_id, from_user_id, to_user_id, stars, comment, created_at) VALUES (?,?,?,?,?,?)",
               (tx["id"], g.user["id"], target["id"], stars, field(d, "comment", required=False, maxlen=500), iso()))
    audit.log(db, "DEAL_FEEDBACK", g.user["id"], tx["id"], {"to": target["public_id"], "stars": stars})
    notify(db, target["id"], f"You received a {stars}-star rating for deal {tx['public_id']}.", f"#/transaction/{tx['public_id']}")
    return jsonify({"ok": True}), 201


# ---------------- feedback about the website (ratings, bugs, ideas, complaints, claims) ----------------
@bp.post("/feedback")
@login_required()
def site_feedback():
    db, d = get_db(), json_body()
    kind = field(d, "kind", choices=("rating", "bug", "idea", "complaint", "claim", "other"))
    stars = field(d, "stars", "int", required=kind == "rating", min=1, max=5)
    msg = field(d, "message", required=kind != "rating", maxlen=2000)
    pid = new_public_id("F")
    db.execute("INSERT INTO site_feedback (public_id, user_id, kind, stars, message, created_at, updated_at) VALUES (?,?,?,?,?,?,?)",
               (pid, g.user["id"], kind, stars, msg, iso(), iso()))
    notify_staff(db, "feedback.handle" if kind != "bug" else "system", f"New {kind} from a user ({pid}).", "#/staff/feedback")
    return jsonify({"id": pid}), 201


@bp.get("/feedback/mine")
@login_required()
def my_feedback():
    return jsonify([{"id": r["public_id"], "kind": r["kind"], "stars": r["stars"], "message": r["message"], "status": r["status"],
                     "staff_note": r["staff_note"], "created_at": r["created_at"]} for r in get_db().execute(
        "SELECT * FROM site_feedback WHERE user_id=? ORDER BY id DESC", (g.user["id"],))])


# ---------------- reports ----------------
@bp.post("/reports")
@login_required()
def report():
    db, d = get_db(), json_body()
    category = field(d, "category", choices=("fake_user", "scam", "fake_listing", "booked_milk_sold_elsewhere", "harassment", "other"))
    desc = field(d, "description", maxlen=2000)
    if len(desc) < 10:
        raise ApiError("Describe what happened (at least a short sentence)", 422)
    tx_id = listing_id = target = None
    if d.get("transaction_id"):
        tx, rel = T.require_access(db, field(d, "transaction_id", maxlen=20), g.user)
        tx_id = tx["id"]
    if d.get("listing_id"):
        lst = db.execute("SELECT * FROM listings WHERE public_id=?", (field(d, "listing_id", maxlen=20),)).fetchone()
        if not lst:
            raise ApiError("Listing not found", 404)
        listing_id, target = lst["id"], lst["owner_id"]
    if d.get("user"):
        t = db.execute("SELECT id FROM users WHERE public_id=? AND role!='admin'", (field(d, "user", maxlen=20),)).fetchone()
        if not t:
            raise ApiError("User not found", 404)
        target = t["id"]
    if target is None:
        raise ApiError("Choose who you are reporting", 422)
    if target == g.user["id"]:
        raise ApiError("You cannot report yourself", 409)
    pid = new_public_id("RP")
    db.execute("INSERT INTO reports (public_id, reporter_id, target_user_id, transaction_id, listing_id, category, description, created_at) "
               "VALUES (?,?,?,?,?,?,?,?)", (pid, g.user["id"], target, tx_id, listing_id, category, desc, iso()))
    audit.log(db, "REPORT_FILED", g.user["id"], tx_id, {"report": pid, "category": category})
    notify_staff(db, "reports.view", f"New report ({category.replace('_', ' ')}) {pid}.", "#/staff/reports")
    return jsonify({"id": pid, "message": "Thank you. The AmataShield team will review your report. "
                    "The time this takes depends on the case."}), 201


@bp.get("/reports/mine")
@login_required()
def my_reports():
    return jsonify([{"id": r["public_id"], "category": r["category"], "status": r["status"], "created_at": r["created_at"]}
                    for r in get_db().execute("SELECT * FROM reports WHERE reporter_id=? ORDER BY id DESC", (g.user["id"],))])


# ---------------- appeals (the user cannot log in, so they prove who they are with phone + password) ----------------
@bp.post("/appeals")
def appeal():
    db, d = get_db(), json_body()
    phone = normalise_phone(d.get("phone"))
    key = ("appeal", phone, request.remote_addr)
    throttle_check(current_app.config, key)
    u = db.execute("SELECT * FROM users WHERE phone=? AND role!='admin'", (phone,)).fetchone()
    if not u or not verify_password(u["password_hash"], str(d.get("password") or "")):
        throttle_fail(key)
        raise ApiError("Wrong phone number or password", 401)
    if u["account_status"] not in ("suspended", "banned"):
        raise ApiError("This account is not suspended", 409)
    if db.execute("SELECT 1 FROM appeals WHERE user_id=? AND status='OPEN'", (u["id"],)).fetchone():
        raise ApiError("You already have an appeal waiting for review", 409)
    msg = field(d, "message", maxlen=3000)
    if len(msg) < 20:
        raise ApiError("Explain why you think the decision is wrong (at least two sentences)", 422)
    pid = new_public_id("AP")
    db.execute("INSERT INTO appeals (public_id, user_id, message, created_at) VALUES (?,?,?,?)", (pid, u["id"], msg, iso()))
    audit.log(db, "APPEAL_FILED", u["id"], None, {"appeal": pid})
    notify_staff(db, "appeals.view", f"New appeal {pid} from {u['full_name']}.", "#/staff/appeals")
    return jsonify({"id": pid, "message": "Your appeal was received. A person who did not make the first decision will "
                    "review it. The time depends on the case; the decision is applied when the review is complete."}), 201


# ---------------- remove a one-sided deal from my list ----------------
@bp.post("/transactions/<pid>/delete")
@login_required()
def delete_deal(pid):
    """Only deals that never became an agreement of both sides (waiting, expired, declined or cancelled before
    agreement) can be removed, and only from the user's own list. The record stays for the other party and
    the audit history."""
    db = get_db()
    tx, rel = T.require_access(db, pid, g.user, party_only=True)
    one_sided = tx["status"] == "REQUESTED" or (tx["status"] in ("EXPIRED", "DECLINED", "CANCELLED")
                                                 and not (tx["seller_accepted_at"] and tx["buyer_accepted_at"]))
    if not one_sided:
        raise ApiError("Only deals that the other side never agreed to can be deleted. Agreed deals stay as a record.", 409)
    if tx["status"] == "REQUESTED":
        T.sweep_expired(db)
        tx = T.get_tx(db, pid)
    if tx["status"] == "REQUESTED":
        new_status = "CANCELLED" if tx["created_by"] == g.user["id"] else "DECLINED"
        db.execute("UPDATE transactions SET status=?, updated_at=? WHERE id=?", (new_status, iso(), tx["id"]))
        T.release_litres(db, tx)
        audit.log(db, "TX_" + new_status, g.user["id"], tx["id"], {"via": "delete"})
        notify(db, T.other_party(tx, g.user["id"]), f"Booking {tx['public_id']} was withdrawn by the other person.",
               f"#/transaction/{tx['public_id']}")
    db.execute("INSERT OR IGNORE INTO deal_hides (user_id, transaction_id, created_at) VALUES (?,?,?)", (g.user["id"], tx["id"], iso()))
    audit.log(db, "TX_HIDDEN_BY_USER", g.user["id"], tx["id"], {})
    return jsonify({"ok": True})

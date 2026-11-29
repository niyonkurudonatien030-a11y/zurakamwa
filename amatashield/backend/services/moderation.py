"""Enforcement: warnings, strikes, suspensions, bans, reinstatement and what the user is told.

Rules from the owner's notes (29 Nov 2026):
* A user who posts fake things (for example sells milk that was already booked) is restricted for some time.
* Repeating it 3 times means a permanent ban.
* The user is told which document they did not follow (Terms, Code of Conduct, role agreement, privacy rules)
  but not the internal details, and is asked to review it. They may appeal if they think they were innocent.
* How long a review takes depends on the case; a decision is applied when the review is complete.
"""
from datetime import timedelta

from flask import current_app

from .. import audit
from ..common import ApiError, iso, now, parse_iso
from .notifier import notify

CATEGORY_LABEL = {"terms": "Terms of Use", "conduct": "Code of Conduct", "role_agreement": "your role agreement",
                  "privacy": "Privacy rules"}
CATEGORY_LINK = {"terms": "/legal.html#terms", "conduct": "/legal.html#conduct", "role_agreement": "/legal.html#roles",
                 "privacy": "/legal.html#privacy"}


def set_status(db, user_id, status, until=None, category=None):
    db.execute("UPDATE users SET account_status=?, is_active=?, suspended_until=?, status_category=?, updated_at=? WHERE id=?",
               (status, 1 if status == "active" else 0, until, category, iso(), user_id))


def status_message(u):
    """The words a suspended/banned user sees at login (no internal details)."""
    doc = CATEGORY_LABEL.get(u["status_category"] or "conduct", "our rules")
    if u["account_status"] == "suspended":
        when = f" until {u['suspended_until'][:10]}" if u["suspended_until"] else ""
        return (f"Your account is suspended{when} because it did not follow {doc}. Please read {doc} again. "
                "If you believe this is a mistake, you can send an appeal and the AmataShield team will review it.")
    if u["account_status"] == "banned":
        return (f"Your account was closed permanently because it did not follow {doc}. "
                "If you believe this is a mistake, you can send an appeal and the AmataShield team will review it.")
    return "This account is not active."


def lift_if_expired(db, u):
    """A suspension with an end date ends by itself. Returns True if the user is active again."""
    if u["account_status"] == "suspended" and u["suspended_until"] and parse_iso(u["suspended_until"]) <= now():
        set_status(db, u["id"], "active")
        audit.log(db, "SUSPENSION_ENDED", None, None, {"user": u["public_id"]})
        return True
    return False


def apply(db, staff, target, action, category, note=None, days=None, strike=False, report_id=None):
    """Record one enforcement action and update the account. Returns a summary dict."""
    if target["role"] == "admin":
        raise ApiError("Staff accounts are handled by the owner, not by moderation", 409)
    if category not in CATEGORY_LABEL:
        raise ApiError("Choose which document was not followed", 422)
    strikes = target["strikes"] + (1 if strike and action in ("WARNING", "SUSPENSION") else 0)
    auto_ban = strike and strikes >= current_app.config["STRIKES_FOR_BAN"]
    if auto_ban:
        action = "BAN"
    until = None
    if action == "SUSPENSION":
        days = int(days or current_app.config["DEFAULT_SUSPENSION_DAYS"])
        if days < 1 or days > 365:
            raise ApiError("Suspension must be between 1 and 365 days", 422)
        until = iso(now() + timedelta(days=days))
    db.execute("INSERT INTO moderation_actions (user_id, action, category, strike, until, internal_note, report_id, by_staff, created_at) "
               "VALUES (?,?,?,?,?,?,?,?,?)", (target["id"], action, category, 1 if strike else 0, until, note, report_id,
                                              staff["id"] if staff else None, iso()))
    db.execute("UPDATE users SET strikes=? WHERE id=?", (strikes, target["id"]))
    doc = CATEGORY_LABEL[category]
    if action == "WARNING":
        notify(db, target["id"], f"Warning from AmataShield: an action on your account did not follow {doc}. "
               f"Please read {doc} again. Repeated problems can lead to suspension.", CATEGORY_LINK[category])
    elif action == "SUSPENSION":
        set_status(db, target["id"], "suspended", until, category)
    elif action == "BAN":
        set_status(db, target["id"], "banned", None, category)
    elif action == "REINSTATE":
        set_status(db, target["id"], "active")
        notify(db, target["id"], "Your AmataShield account is active again.", "#/dashboard")
    audit.log(db, f"MODERATION_{action}", staff["id"] if staff else None, None,
              {"user": target["public_id"], "category": category, "strike": bool(strike), "strikes": strikes,
               "until": until, "auto_ban": auto_ban})
    return {"action": action, "strikes": strikes, "until": until, "auto_ban": auto_ban}

"""Notifications: always in the app; also by email when the user has a verified email and email is set up.
SMS is not used in the pilot (see the technical report, section on SMS options)."""
from ..common import iso
from . import mailer


def notify(db, user_id, message, link=None, email=True):
    if not user_id:
        return
    db.execute("INSERT INTO notifications (user_id, message, link, created_at) VALUES (?,?,?,?)",
               (user_id, message, link, iso()))
    if email:
        u = db.execute("SELECT email, email_verified, notify_email, account_status FROM users WHERE id=?", (user_id,)).fetchone()
        if u and u["email"] and u["email_verified"] and u["notify_email"] and u["account_status"] == "active":
            mailer.queue(u["email"], "AmataShield notification", message)


def notify_staff(db, perm, message, link=None):
    """Tell every active staff member whose role has `perm` (in the app only)."""
    from ..staff import can
    for u in db.execute("SELECT * FROM users WHERE role='admin' AND is_active=1"):
        if can(u, perm):
            notify(db, u["id"], message, link, email=False)

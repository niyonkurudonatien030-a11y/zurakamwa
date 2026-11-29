"""Apply the retention rules of Privacy Policy version 1.0 (29 November 2026).

  Account details ............ kept while the account is used and 3 months after the user stops using it
  Deal records and evidence .. kept 1 year after the user stops using the account (or deletes it)
  Other data ................. 10 days (one-time codes, read notifications, closed reset requests)

"Stops using" = the account was closed by the user, or nobody logged in for INACTIVE_DAYS (default 365).

The owner's note says to turn this on when real users come. It does nothing unless you pass --apply AND the
environment variable RETENTION_ENABLED=1 is set (on Render: Environment > add RETENTION_ENABLED=1, then run it
daily with a Render Cron Job:  python scripts/retention.py --apply ). Without both, it only prints what it would do.

Evidence files and the audit history are protected by database triggers. For deals past their retention time this
script deletes the evidence FILES from disk and removes personal text from the deal, but keeps the anonymous rows,
so the tamper-evident history still verifies.
"""
import argparse
import os
import sys
from datetime import timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from backend.common import iso, now  # noqa: E402
from backend.config import load_config  # noqa: E402
from backend.database import connect  # noqa: E402

ACCOUNT_DAYS, DEAL_DAYS, SHORT_DAYS = 90, 365, 10


def stopped_using_before(db, days, inactive_days):
    """Users who closed their account, or were inactive, more than `days` ago."""
    cut = iso(now() - timedelta(days=days))
    inactive_cut = iso(now() - timedelta(days=inactive_days + days))
    return db.execute(
        "SELECT * FROM users WHERE role!='admin' AND ((account_status='closed' AND closed_at < ?) OR "
        "(account_status!='closed' AND COALESCE(last_seen_at, created_at) < ?))", (cut, inactive_cut)).fetchall()


def run(apply=False, inactive_days=365, cfg=None):
    cfg = cfg or load_config()
    db = connect(cfg["DATABASE_PATH"])
    report = {"short_lived_rows": 0, "accounts_anonymised": 0, "deals_anonymised": 0, "files_deleted": 0}
    try:
        db.execute("BEGIN IMMEDIATE")
        short = iso(now() - timedelta(days=SHORT_DAYS))
        for sql in ("DELETE FROM otp_codes WHERE created_at < ?",
                    "DELETE FROM notifications WHERE is_read=1 AND created_at < ?",
                    "DELETE FROM reset_requests WHERE status IN ('DONE','CLOSED') AND created_at < ?"):
            report["short_lived_rows"] += db.execute(sql, (short,)).rowcount

        # deals of people who stopped using AmataShield more than a year ago (only when every party has stopped)
        gone_year = {u["id"] for u in stopped_using_before(db, DEAL_DAYS, inactive_days)}
        for tx in db.execute("SELECT * FROM transactions WHERE status IN ('COMPLETED','EXPIRED','DECLINED','CANCELLED') "
                             "AND terms IS NOT '[removed]'").fetchall():
            if tx["seller_id"] in gone_year and tx["buyer_id"] in gone_year:
                for ev in db.execute("SELECT stored_filename FROM evidence WHERE transaction_id=?", (tx["id"],)):
                    p = Path(cfg["EVIDENCE_DIR"]) / ev["stored_filename"]
                    if p.exists():
                        report["files_deleted"] += 1
                        if apply:
                            p.unlink()
                db.execute("UPDATE transactions SET terms='[removed]', location_name='[removed]', pickup_name=NULL, "
                           "dropoff_name=NULL, pickup_lat=NULL, pickup_lon=NULL, dropoff_lat=NULL, dropoff_lon=NULL WHERE id=?",
                           (tx["id"],))
                db.execute("UPDATE payments SET method_detail=NULL, reference=NULL WHERE transaction_id=?", (tx["id"],))
                report["deals_anonymised"] += 1

        # account details 3 months after the user stopped using the account
        for u in stopped_using_before(db, ACCOUNT_DAYS, inactive_days):
            if u["full_name"] == "Deleted user":
                continue
            for d in db.execute("SELECT stored_filename FROM verification_docs WHERE user_id=?", (u["id"],)):
                p = Path(cfg["DOCS_DIR"]) / d["stored_filename"]
                if p.exists() and apply:
                    p.unlink()
            db.execute("DELETE FROM verification_docs WHERE user_id=?", (u["id"],))
            db.execute("DELETE FROM payment_methods WHERE user_id=?", (u["id"],))
            db.execute("DELETE FROM follows WHERE follower_id=? OR followee_id=?", (u["id"], u["id"]))
            db.execute("UPDATE users SET full_name='Deleted user', phone=?, email=NULL, business_name=NULL, sector=NULL, "
                       "latitude=NULL, longitude=NULL, photo_filename=NULL, password_hash='!', account_status='closed', "
                       "is_active=0, closed_at=COALESCE(closed_at, ?) WHERE id=?", (f"deleted:{u['public_id']}", iso(), u["id"]))
            report["accounts_anonymised"] += 1
        db.execute("COMMIT" if apply else "ROLLBACK")
    except Exception:
        if db.in_transaction:
            db.execute("ROLLBACK")
        raise
    finally:
        db.close()
    return report


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--apply", action="store_true", help="really delete (also needs RETENTION_ENABLED=1)")
    ap.add_argument("--inactive-days", type=int, default=int(os.getenv("INACTIVE_DAYS", "365")))
    a = ap.parse_args()
    really = a.apply and os.getenv("RETENTION_ENABLED", "0") == "1"
    if a.apply and not really:
        print("RETENTION_ENABLED is not 1: running as a dry run only.")
    print(("APPLIED: " if really else "DRY RUN (nothing changed): ") + str(run(really, a.inactive_days)))

"""SQLite connection handling.

isolation_level=None means we control transactions explicitly: app.py issues BEGIN IMMEDIATE for every
write request and commits only if the response succeeded, so a failed request never half-saves.
"""
import sqlite3

from flask import current_app, g


def connect(path):
    con = sqlite3.connect(path, isolation_level=None, timeout=15)
    con.row_factory = sqlite3.Row
    con.execute("PRAGMA foreign_keys = ON")
    return con


def get_db():
    if "db" not in g:
        g.db = connect(current_app.config["DATABASE_PATH"])
    return g.db


def close_db(_exc=None):
    db = g.pop("db", None)
    if db is not None:
        if db.in_transaction:
            db.execute("ROLLBACK")
        db.close()


# Columns added after version 1.1. SQLite cannot add UNIQUE/CHECK columns, so rules live in the code
# and a unique index protects usernames. Each entry: (table, column, SQL type and default).
MIGRATIONS = [
    ("users", "username", "TEXT"),                     # staff sign-in name (staff only)
    ("users", "staff_role", "TEXT"),                   # owner | it_admin | operations | dispute_reviewer | legal_adviser
    ("users", "totp_secret", "TEXT"),                  # authenticator-app secret (staff)
    ("users", "totp_pending", "TEXT"),                 # secret shown during enrolment, not yet confirmed
    ("users", "must_change_password", "INTEGER NOT NULL DEFAULT 0"),
    ("users", "account_kind", "TEXT NOT NULL DEFAULT 'personal'"),   # personal | company | cooperative
    ("users", "email_verified", "INTEGER NOT NULL DEFAULT 0"),
    ("users", "language", "TEXT NOT NULL DEFAULT 'en'"),
    ("users", "theme", "TEXT NOT NULL DEFAULT 'light'"),
    ("users", "notify_email", "INTEGER NOT NULL DEFAULT 1"),
    ("users", "photo_filename", "TEXT"),
    ("users", "account_status", "TEXT NOT NULL DEFAULT 'active'"),  # active | self_deactivated | suspended | banned | closed
    ("users", "suspended_until", "TEXT"),
    ("users", "status_category", "TEXT"),              # which document was not followed: terms | conduct | role_agreement | privacy
    ("users", "strikes", "INTEGER NOT NULL DEFAULT 0"),
    ("users", "closed_at", "TEXT"),
    ("users", "last_seen_at", "TEXT"),
    ("users", "policy_version", "TEXT"),
]


def migrate(con):
    for table, column, decl in MIGRATIONS:
        cols = {r[1] for r in con.execute(f"PRAGMA table_info({table})")}
        if column not in cols:
            con.execute(f"ALTER TABLE {table} ADD COLUMN {column} {decl}")
    con.execute("CREATE UNIQUE INDEX IF NOT EXISTS idx_users_username ON users(username) WHERE username IS NOT NULL")
    con.execute("UPDATE users SET account_status='suspended' WHERE is_active=0 AND account_status='active'")
    con.execute("UPDATE users SET staff_role='owner' WHERE role='admin' AND staff_role IS NULL")


def init_db(db_path, schema_path):
    con = connect(db_path)
    try:
        con.execute("PRAGMA journal_mode = WAL")
        with open(schema_path, encoding="utf-8") as fh:
            con.executescript(fh.read())
        migrate(con)
    finally:
        con.close()


def rows(cur):
    return [dict(r) for r in cur.fetchall()]

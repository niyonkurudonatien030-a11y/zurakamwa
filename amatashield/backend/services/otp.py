"""One-time codes.

* Six-digit codes for password reset, email verification and staff email sign-in. Only a salted hash is
  stored; codes expire after 10 minutes and allow 5 attempts.
* Authenticator-app codes (TOTP, RFC 6238) for staff, implemented with the standard library so no extra
  package is needed. Works with Google Authenticator, Microsoft Authenticator and similar apps.
"""
import base64
import hashlib
import hmac
import secrets
import struct
import time
from datetime import timedelta
from urllib.parse import quote

from flask import current_app

from ..common import ApiError, iso, now, parse_iso

CODE_MINUTES = 10
MAX_ATTEMPTS = 5


def _hash(code):
    key = current_app.config["SECRET_KEY"].encode()
    return hmac.new(key, str(code).encode(), hashlib.sha256).hexdigest()


def issue(db, user_id, purpose, channel, target=None):
    """Create a fresh code (older unused codes for the same purpose stop working) and return it."""
    db.execute("UPDATE otp_codes SET used_at=? WHERE user_id=? AND purpose=? AND used_at IS NULL", (iso(), user_id, purpose))
    code = f"{secrets.randbelow(1_000_000):06d}"
    db.execute("INSERT INTO otp_codes (user_id, purpose, channel, code_hash, target, expires_at, created_at) "
               "VALUES (?,?,?,?,?,?,?)",
               (user_id, purpose, channel, _hash(code), target, iso(now() + timedelta(minutes=CODE_MINUTES)), iso()))
    return code


def check(db, user_id, purpose, code):
    """Return the code row if the code is right; count a failed attempt otherwise."""
    row = db.execute("SELECT * FROM otp_codes WHERE user_id=? AND purpose=? AND used_at IS NULL ORDER BY id DESC LIMIT 1",
                     (user_id, purpose)).fetchone()
    if not row or parse_iso(row["expires_at"]) < now():
        raise ApiError("This code has expired or was never sent. Ask for a new code.", 400, "CODE_EXPIRED")
    if row["attempts"] >= MAX_ATTEMPTS:
        raise ApiError("Too many wrong codes. Ask for a new code.", 429, "CODE_LOCKED")
    if not hmac.compare_digest(row["code_hash"], _hash(str(code or "").strip())):
        db.execute("UPDATE otp_codes SET attempts=attempts+1 WHERE id=?", (row["id"],))
        # The failed attempt must be saved even though the request fails, so commit it now.
        db.execute("COMMIT")
        db.execute("BEGIN IMMEDIATE")
        raise ApiError("Wrong code", 400, "CODE_WRONG")
    db.execute("UPDATE otp_codes SET used_at=? WHERE id=?", (iso(), row["id"]))
    return row


# ---------------- TOTP (authenticator app) ----------------
def new_totp_secret():
    return base64.b32encode(secrets.token_bytes(20)).decode().rstrip("=")


def totp_now(secret, t=None, step=30, digits=6):
    key = base64.b32decode(secret + "=" * (-len(secret) % 8), casefold=True)
    counter = int((t if t is not None else time.time()) // step)
    digest = hmac.new(key, struct.pack(">Q", counter), hashlib.sha1).digest()
    offset = digest[-1] & 0x0F
    value = struct.unpack(">I", digest[offset:offset + 4])[0] & 0x7FFFFFFF
    return f"{value % (10 ** digits):0{digits}d}"


def totp_ok(secret, code, window=1):
    code = str(code or "").strip().replace(" ", "")
    if not secret or len(code) != 6 or not code.isdigit():
        return False
    t = time.time()
    return any(hmac.compare_digest(totp_now(secret, t + k * 30), code) for k in range(-window, window + 1))


def otpauth_uri(secret, username):
    label = quote(f"AmataShield:{username}")
    return f"otpauth://totp/{label}?secret={secret}&issuer=AmataShield&digits=6&period=30"

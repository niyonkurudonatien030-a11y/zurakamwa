"""Email delivery (password-reset codes, email verification, staff codes and notifications).

Uses any SMTP server, for example a Gmail account with an "app password":
  SMTP_HOST=smtp.gmail.com  SMTP_PORT=587  SMTP_USER=you@gmail.com  SMTP_PASSWORD=<app password>  MAIL_FROM=you@gmail.com
Emails are queued during the request and sent only after the database change is saved, in a background
thread, so a slow mail server never holds the database lock. In tests, messages go to app.config["OUTBOX"].
"""
import logging
import smtplib
import ssl
import threading
from email.message import EmailMessage

from flask import current_app, g


def enabled():
    cfg = current_app.config
    return bool(cfg.get("TESTING") or (cfg.get("SMTP_HOST") and cfg.get("MAIL_FROM")))


def queue(to, subject, body):
    if not to or not enabled():
        return False
    g.setdefault("mail_queue", []).append((to, subject, body))
    return True


def _send_all(cfg, messages):
    for to, subject, body in messages:
        msg = EmailMessage()
        msg["From"], msg["To"], msg["Subject"] = cfg["MAIL_FROM"], to, subject
        msg.set_content(body + "\n\n-- AmataShield (automatic message, please do not reply with passwords or PINs)")
        try:
            with smtplib.SMTP(cfg["SMTP_HOST"], int(cfg.get("SMTP_PORT") or 587), timeout=20) as s:
                s.starttls(context=ssl.create_default_context())
                if cfg.get("SMTP_USER"):
                    s.login(cfg["SMTP_USER"], cfg.get("SMTP_PASSWORD") or "")
                s.send_message(msg)
        except Exception:  # never crash the app because email failed; the user can ask again
            logging.exception("Email to %s failed", to)


def flush(committed):
    """Called after the response: send queued mail only if the database change was committed."""
    messages = g.pop("mail_queue", None)
    if not messages or not committed:
        return
    cfg = current_app.config
    if cfg.get("TESTING"):
        cfg.setdefault("OUTBOX", []).extend({"to": t, "subject": s, "body": b} for t, s, b in messages)
        return
    snapshot = {k: cfg.get(k) for k in ("SMTP_HOST", "SMTP_PORT", "SMTP_USER", "SMTP_PASSWORD", "MAIL_FROM")}
    threading.Thread(target=_send_all, args=(snapshot, messages), daemon=True).start()

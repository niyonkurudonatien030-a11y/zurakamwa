"""Configuration. Values come from environment variables (see .env.example)."""
import os
import secrets
from pathlib import Path

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parent.parent
load_dotenv(ROOT / ".env")


def _secret_key(data_dir: Path) -> str:
    """Use SECRET_KEY from the environment, else create and reuse a random local key file."""
    env_key = os.getenv("SECRET_KEY", "").strip()
    if env_key:
        return env_key
    data_dir.mkdir(parents=True, exist_ok=True)
    key_file = data_dir / "secret.key"
    if not key_file.exists():
        key_file.write_text(secrets.token_hex(32))
        try:
            key_file.chmod(0o600)
        except OSError:
            pass
    return key_file.read_text().strip()


def _flag(name, default="0"):
    return (os.getenv(name) or default).strip().lower() in ("1", "true", "yes", "on")


def load_config(overrides=None) -> dict:
    data_dir = Path(os.getenv("DATA_DIR", ROOT / "data"))
    on_render = bool(os.getenv("RENDER"))   # Render sets RENDER=true on its servers
    cfg = {
        "DATA_DIR": data_dir,
        "DATABASE_PATH": str(data_dir / "amatashield.db"),
        "EVIDENCE_DIR": data_dir / "evidence",
        "SCHEMA_PATH": ROOT / "database" / "schema.sql",
        "FRONTEND_DIR": ROOT / "frontend",
        "GEMINI_API_KEY": os.getenv("GEMINI_API_KEY", "").strip(),
        "GEMINI_MODEL": os.getenv("GEMINI_MODEL", "gemini-2.5-flash").strip(),
        "GOOGLE_MAPS_API_KEY": os.getenv("GOOGLE_MAPS_API_KEY", "").strip(),
        "MAX_UPLOAD_BYTES": int(os.getenv("MAX_UPLOAD_MB", "8")) * 1024 * 1024,
        "BOOKING_HOLD_SECONDS": int(os.getenv("BOOKING_HOLD_SECONDS", "60")),
        "ON_RENDER": on_render,
        "SESSION_COOKIE_SECURE": _flag("SESSION_COOKIE_SECURE", "1" if on_render else "0"),   # HTTPS-only cookies on Render
        "STORAGE_PERSISTENT": _flag("STORAGE_PERSISTENT"),   # 1 only when DATA_DIR is on a persistent disk
        # Settings from the first Render deployment (kept so the existing service needs no changes):
        "ADMIN_PHONE": os.getenv("ADMIN_PHONE", "").strip(),
        "ADMIN_PASSWORD": os.getenv("ADMIN_PASSWORD", ""),
        "ADMIN_NAME": os.getenv("ADMIN_NAME", "System Administrator").strip(),
        "SESSION_COOKIE_HTTPONLY": True,
        "SESSION_COOKIE_SAMESITE": "Lax",
        "PERMANENT_SESSION_LIFETIME": 60 * 60 * 24 * 7,
        "LOGIN_MAX_FAILURES": 5,
        "LOGIN_WINDOW_SECONDS": 600,
        "TESTING": False,
        # ---- version 1.2 ----
        "SMTP_HOST": os.getenv("SMTP_HOST", "").strip(),
        "SMTP_PORT": int(os.getenv("SMTP_PORT") or "587"),
        "SMTP_USER": os.getenv("SMTP_USER", "").strip(),
        "SMTP_PASSWORD": os.getenv("SMTP_PASSWORD", "").strip(),
        "MAIL_FROM": os.getenv("MAIL_FROM", "").strip(),
        "SUPPORT_WHATSAPP": os.getenv("SUPPORT_WHATSAPP", "").strip(),   # official support number shown to users
        "CONTACT_EMAIL": os.getenv("CONTACT_EMAIL", "").strip(),
        "CONTACT_PHONE": os.getenv("CONTACT_PHONE", "").strip(),
        "STAFF_OWNER_USERNAME": os.getenv("STAFF_OWNER_USERNAME", "").strip(),
        "STAFF_OWNER_PASSWORD": os.getenv("STAFF_OWNER_PASSWORD", ""),
        "STAFF_OWNER_EMAIL": os.getenv("STAFF_OWNER_EMAIL", "").strip(),
        "PROFILE_PHOTOS_ENABLED": os.getenv("PROFILE_PHOTOS_ENABLED", "0") == "1",   # hidden until real users come
        "RETENTION_ENABLED": os.getenv("RETENTION_ENABLED", "0") == "1",
        "DEFAULT_SUSPENSION_DAYS": int(os.getenv("DEFAULT_SUSPENSION_DAYS") or "7"),
        "STRIKES_FOR_BAN": 3,
        "TRUST_PROXY": _flag("TRUST_PROXY", "1" if on_render else "0"),
        # DEMO_DATA is the name used by the first deployment; LOAD_SAMPLE_DATA is the same switch
        "LOAD_SAMPLE_DATA": _flag("LOAD_SAMPLE_DATA") or _flag("DEMO_DATA"),
        "POLICY_VERSION": "1.0",
        "POLICY_DATE": "2026-11-29",
    }
    if overrides:
        cfg.update(overrides)
    if cfg.get("DEMO_DATA"):          # old name of the same switch
        cfg["LOAD_SAMPLE_DATA"] = True
    if "SECRET_KEY" not in cfg:
        cfg["SECRET_KEY"] = _secret_key(Path(cfg["DATA_DIR"]))
    cfg["DOCS_DIR"] = Path(cfg["DATA_DIR"]) / "private"
    cfg["MAX_CONTENT_LENGTH"] = cfg["MAX_UPLOAD_BYTES"] + 1024 * 64
    return cfg

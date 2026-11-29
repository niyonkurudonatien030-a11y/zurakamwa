"""Create (or reset) a staff account on the server:   python scripts/create_admin.py USERNAME [owner|it_admin|operations|dispute_reviewer|legal_adviser] [FULL NAME]
The password is asked on the keyboard (not shown): 12+ characters with a-z, A-Z, 0-9 and a symbol. The authenticator app is
set up at the first sign-in on /staff.html. Run it where the database lives (your computer, or Render Shell on a paid plan).
On Render's free plan use the STAFF_OWNER_USERNAME / STAFF_OWNER_PASSWORD environment variables instead."""
import getpass
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from backend.common import ApiError, check_staff_password, iso, new_public_id  # noqa: E402
from backend.config import load_config  # noqa: E402
from backend.database import connect, init_db  # noqa: E402
from backend.security import hash_password  # noqa: E402
from backend.staff import STAFF_ROLES  # noqa: E402

if len(sys.argv) < 2:
    sys.exit(__doc__)
username = sys.argv[1].lower()
role = sys.argv[2] if len(sys.argv) > 2 else "owner"
if role not in STAFF_ROLES:
    sys.exit("role must be one of: " + ", ".join(STAFF_ROLES))
name = " ".join(sys.argv[3:]) or username
cfg = load_config()
init_db(cfg["DATABASE_PATH"], cfg["SCHEMA_PATH"])
try:
    password = getpass.getpass("New staff password: ")
    check_staff_password(password)
except ApiError as exc:
    sys.exit(exc.message)
con = connect(cfg["DATABASE_PATH"])
ts = iso()
row = con.execute("SELECT id FROM users WHERE username=?", (username,)).fetchone()
if row:
    con.execute("UPDATE users SET password_hash=?, staff_role=?, totp_secret=NULL, totp_pending=NULL, is_active=1, "
                "account_status='active', updated_at=? WHERE id=?", (hash_password(password), role, ts, row["id"]))
    print("Staff account reset (authenticator must be set up again):", username)
else:
    con.execute("INSERT INTO users (public_id, full_name, phone, password_hash, role, staff_role, username, is_verified, consent_at, "
                "created_at, updated_at) VALUES (?,?,?,?,'admin',?,?,1,?,?,?)",
                (new_public_id("U"), name, f"staff:{username}", hash_password(password), role, username, ts, ts, ts))
    print("Staff account created:", username, role)
con.close()

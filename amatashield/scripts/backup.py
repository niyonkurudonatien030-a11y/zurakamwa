"""Make a consistent backup of the database and all evidence files:   python scripts/backup.py
Writes backups/amatashield-YYYYMMDD-HHMMSS.zip. Copy that zip somewhere else (another computer, cloud drive)."""
import sqlite3
import sys
import tempfile
import zipfile
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from backend.config import load_config  # noqa: E402

cfg = load_config()
out_dir = ROOT / "backups"
out_dir.mkdir(exist_ok=True)
stamp = datetime.now(timezone.utc).strftime("%Y%m%d-%H%M%S")
target = out_dir / f"amatashield-{stamp}.zip"
with tempfile.TemporaryDirectory() as tmp:
    copy = Path(tmp) / "amatashield.db"
    src = sqlite3.connect(cfg["DATABASE_PATH"])
    dst = sqlite3.connect(copy)
    src.backup(dst)          # SQLite's online backup: safe while the app is running
    dst.close(); src.close()
    with zipfile.ZipFile(target, "w", zipfile.ZIP_DEFLATED) as zf:
        zf.write(copy, "amatashield.db")
        ev = Path(cfg["EVIDENCE_DIR"])
        if ev.exists():
            for f in ev.rglob("*"):
                if f.is_file():
                    zf.write(f, "evidence/" + str(f.relative_to(ev)))
print("Backup written:", target)

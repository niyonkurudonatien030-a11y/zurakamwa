"""Hosting behaviour: health page, HTTPS headers, proxy IPs, demo data, first admin, flat upload layout, backups."""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path

from backend.app import create_app
from backend.security import reset_throttle
from tests.helpers import Api, BaseCase

ROOT = Path(__file__).resolve().parent.parent


def make_app(tmp, **overrides):
    cfg = {"DATA_DIR": tmp, "DATABASE_PATH": str(tmp / "t.db"), "EVIDENCE_DIR": tmp / "evidence", "SECRET_KEY": "k", "TESTING": True, "GEMINI_API_KEY": ""}
    cfg.update(overrides)
    return create_app(cfg)


class HostingConfigTests(BaseCase):
    def test_health_reports_storage_mode(self):
        r = Api(self.app).get("/api/health").get_json()
        self.assertEqual((r["status"], r["storage"], r["demo_data"]), ("ok", "temporary", False))
        app2 = make_app(self.tmp / "b", STORAGE_PERSISTENT=True)
        self.assertEqual(Api(app2).get("/api/health").get_json()["storage"], "persistent")

    def test_hsts_only_when_secure_cookies_enabled(self):
        self.assertNotIn("Strict-Transport-Security", Api(self.app).get("/api/health").headers)
        app2 = make_app(self.tmp / "b", SESSION_COOKIE_SECURE=True)
        self.assertIn("Strict-Transport-Security", Api(app2).get("/api/health").headers)

    def test_proxy_headers_give_each_visitor_their_own_login_throttle(self):
        a = self.user("farmer")
        app2 = make_app(self.tmp / "b", TRUST_PROXY=True)
        c = app2.test_client()
        h = {"X-Requested-With": "AmataShield"}
        bad = {"phone": "0788555555", "password": "x"}
        for _ in range(5):
            c.post("/api/auth/login", json=bad, headers={**h, "X-Forwarded-For": "10.0.0.1"})
        self.assertEqual(c.post("/api/auth/login", json=bad, headers={**h, "X-Forwarded-For": "10.0.0.1"}).status_code, 429)
        self.assertEqual(c.post("/api/auth/login", json=bad, headers={**h, "X-Forwarded-For": "10.0.0.2"}).status_code, 401)

    def test_wsgi_entry_points_exist(self):
        env = dict(os.environ, DATA_DIR=str(self.tmp / "w"))
        code = "import run, wsgi; assert run.app is run.application is wsgi.application; print('ok')"
        out = subprocess.run([sys.executable, "-c", code], cwd=ROOT, env=env, capture_output=True, text=True)
        self.assertEqual(out.stdout.strip(), "ok", out.stderr)

    def test_requirements_include_gunicorn_and_hosting_files_exist(self):
        self.assertIn("gunicorn", (ROOT / "requirements.txt").read_text().lower())
        for f in ("Procfile", "render.yaml", ".python-version", ".env.example", "wsgi.py"):
            self.assertTrue((ROOT / f).exists(), f)
        self.assertIn("run:app", (ROOT / "Procfile").read_text())
        self.assertIn("healthCheckPath: /api/health", (ROOT / "render.yaml").read_text())
        try:
            import yaml
        except ImportError:
            return
        data = yaml.safe_load((ROOT / "render.yaml").read_text())
        self.assertEqual(data["services"][0]["healthCheckPath"], "/api/health")


class BootstrapTests(BaseCase):
    def test_demo_data_loads_once_and_demo_admin_is_disabled(self):
        t = self.tmp / "demo"
        app = make_app(t, DEMO_DATA=True)
        farmer = Api(app)
        self.assertEqual(farmer.post("/api/auth/login", {"phone": "0788000002", "password": "Demo1234!"}).status_code, 200)
        staff = Api(app)   # the demo staff password is public, so the demo staff account is switched off on servers
        self.assertEqual(staff.post("/api/staff/login", {"username": "admin", "password": "Demo#Staff2026"}).status_code, 401)
        app2 = make_app(t, DEMO_DATA=True)            # second start must not duplicate or crash
        buyer = Api(app2)
        buyer.post("/api/auth/login", {"phone": "0788000004", "password": "Demo1234!"})
        self.assertEqual(len(buyer.get("/api/listings?type=SELL").get_json()), 3)

    def test_demo_data_never_loads_into_a_database_that_has_users(self):
        t = self.tmp / "real"
        app = make_app(t)
        Api(app).post("/api/auth/register", {"full_name": "Real Farmer", "phone": "0788111111", "password": "Secret123", "role": "farmer", "consent": True})
        app2 = make_app(t, DEMO_DATA=True)
        self.assertEqual(Api(app2).post("/api/auth/login", {"phone": "0788000002", "password": "Demo1234!"}).status_code, 401)

    def test_first_admin_from_environment(self):
        t = self.tmp / "adm"
        app = make_app(t, ADMIN_PHONE="0788777777", ADMIN_PASSWORD="StrongPass1", ADMIN_NAME="Donatien")
        from backend.services.otp import totp_now
        a = Api(app)
        self.assertEqual(a.post("/api/auth/login", {"phone": "0788777777", "password": "StrongPass1"}).get_json()["code"], "STAFF_LOGIN")
        step = a.post("/api/staff/login", {"username": "admin", "password": "StrongPass1"}).get_json()
        self.assertEqual(step["step"], "enroll")
        r = a.post("/api/staff/verify", {"method": "totp", "code": totp_now(step["secret"])}).get_json()
        self.assertTrue(r["must_change_password"])                      # old 8-character password must be replaced
        self.assertEqual(a.get("/api/admin/users").status_code, 403)
        self.assertEqual(a.post("/api/users/me/password", {"current_password": "StrongPass1", "new_password": "Owner#Strong2026"}).status_code, 200)
        self.assertEqual(a.get("/api/admin/users").status_code, 200)
        make_app(t, ADMIN_PHONE="0788777777", ADMIN_PASSWORD="StrongPass1")     # restart: no duplicate, no error
        self.assertEqual(len(a.get("/api/staff/members").get_json()), 1)

    def test_weak_admin_password_is_ignored(self):
        app = make_app(self.tmp / "weak", ADMIN_PHONE="0788777778", ADMIN_PASSWORD="short")
        self.assertEqual(Api(app).post("/api/staff/login", {"username": "admin", "password": "short"}).status_code, 401)


class FlatLayoutAndBackupTests(BaseCase):
    def test_app_starts_when_routes_services_ai_are_in_the_repo_root(self):
        """Simulates uploading the folders flat, as happened on GitHub from a phone."""
        flat = self.tmp / "flat"
        shutil.copytree(ROOT, flat, ignore=shutil.ignore_patterns("__pycache__", "data", "tests", ".git", "backups"))
        for d in ("routes", "services", "ai"):
            shutil.move(str(flat / "backend" / d), str(flat / d))
            init = flat / d / "__init__.py"
            if init.exists():
                init.unlink()                  # a phone upload usually loses these empty files too
        self.assertFalse((flat / "backend" / "routes").exists())
        code = ("from run import app\nc = app.test_client(); h = {'X-Requested-With': 'AmataShield'}\n"
                "r = c.post('/api/auth/register', json={'full_name':'Flat Test','phone':'0788123123','password':'Secret123','role':'farmer','consent':True}, headers=h)\n"
                "print(r.status_code, c.get('/api/health').get_json()['status'], len(app.url_map._rules) > 50)")
        env = dict(os.environ, DATA_DIR=str(self.tmp / "flatdata"))
        out = subprocess.run([sys.executable, "-c", code], cwd=flat, env=env, capture_output=True, text=True)
        self.assertEqual(out.stdout.strip(), "201 ok True", out.stderr[-800:])

    def test_backup_script_creates_zip_with_database_and_evidence(self):
        farmer, buyer = self.user("farmer"), self.user("buyer")
        tx = self.agreed_deal(farmer, buyer)
        self.photo(farmer, tx, "delivery_photo")
        env = dict(os.environ, DATA_DIR=str(self.tmp))
        out = subprocess.run([sys.executable, "scripts/backup.py"], cwd=ROOT, env=env, capture_output=True, text=True)
        self.assertIn("Backup written", out.stdout, out.stderr)
        z = Path(out.stdout.split(": ", 1)[1].strip())
        try:
            names = zipfile.ZipFile(z).namelist()
            self.assertIn("amatashield.db", names)
            self.assertTrue(any(n.startswith("evidence/") for n in names))
        finally:
            z.unlink(); shutil.rmtree(ROOT / "backups", ignore_errors=True)


if __name__ == "__main__":
    unittest.main()

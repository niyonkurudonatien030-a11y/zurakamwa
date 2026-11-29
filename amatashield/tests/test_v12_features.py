"""Version 1.2 features from the owner's handwritten notes (29 Nov 2026)."""
import re
from datetime import datetime, timedelta, timezone

from backend import common
from backend.services.otp import totp_now
from tests.helpers import Api, BaseCase, jpeg


def code_from_outbox(app, to=None):
    mails = [m for m in app.config.get("OUTBOX", []) if to is None or m["to"] == to]
    return re.search(r"\b(\d{6})\b", mails[-1]["body"]).group(1)


class StaffSignInTests(BaseCase):
    def test_users_cannot_use_staff_accounts_on_the_user_login(self):
        self.make_admin()
        r = Api(self.app).post("/api/auth/login", {"phone": "0788000001", "password": "x"})
        self.assertEqual(r.status_code, 401)

    def test_enrolment_then_totp_code_then_wrong_code(self):
        owner = self.make_admin()
        r = owner.post("/api/staff/members", {"full_name": "Grace Ops", "username": "grace", "staff_role": "operations"})
        self.assertEqual(r.status_code, 201, r.get_json())
        temp = r.get_json()["temporary_password"]
        common.check_staff_password(temp)  # the generated password itself meets the staff rule
        api = Api(self.app)
        step = api.post("/api/staff/login", {"username": "grace", "password": temp}).get_json()
        self.assertEqual(step["step"], "enroll")
        self.assertTrue(step["otpauth_uri"].startswith("otpauth://totp/"))
        self.assertEqual(api.post("/api/staff/verify", {"method": "totp", "code": "000000"}).status_code, 400)
        r = api.post("/api/staff/verify", {"method": "totp", "code": totp_now(step["secret"])})
        self.assertTrue(r.get_json()["must_change_password"])
        # a temporary password blocks staff work until it is changed, and the new one must be strong
        self.assertEqual(api.get("/api/staff/docs").status_code, 403)  # staff tools stay locked until it is changed
        self.assertEqual(api.post("/api/users/me/password", {"current_password": temp, "new_password": "weakpass1"}).status_code, 422)
        self.assertEqual(api.post("/api/users/me/password", {"current_password": temp, "new_password": "Grace#Strong2026"}).status_code, 200)
        # next sign-in asks for the code (already enrolled)
        again = Api(self.app)
        self.assertEqual(again.post("/api/staff/login", {"username": "grace", "password": "Grace#Strong2026"}).get_json()["step"], "otp")

    def test_email_code_for_staff(self):
        from backend.database import connect
        self.make_admin()
        con = connect(str(self.tmp / "t.db"))
        con.execute("UPDATE users SET email='owner@example.com' WHERE username='admin_owner'")
        con.close()
        api = Api(self.app)
        step = api.post("/api/staff/login", {"username": "admin_owner", "password": self.STAFF_PW}).get_json()
        self.assertIn("email", step["methods"])
        self.assertEqual(api.post("/api/staff/otp/email").status_code, 200)
        code = code_from_outbox(self.app, "owner@example.com")
        self.assertEqual(api.post("/api/staff/verify", {"method": "email", "code": code}).status_code, 200)
        self.assertEqual(api.get("/api/staff/overview").status_code, 200)

    def test_staff_password_rule(self):
        for bad in ("short1A!", "alllowercase12!", "ALLUPPERCASE12!", "NoNumbersHere!!", "NoSpecial12345A"):
            with self.assertRaises(common.ApiError):
                common.check_staff_password(bad)
        common.check_staff_password("Good#Password1")

    def test_least_privilege(self):
        legal = self.make_admin("legal_adviser")
        it = self.make_admin("it_admin")
        ops = self.make_admin("operations")
        farmer, buyer = self.user("farmer"), self.user("buyer")
        tx = self.agreed_deal(farmer, buyer)
        self.assertEqual(legal.get(f"/api/transactions/{tx}").status_code, 200)        # read-only access to cases
        self.assertEqual(legal.post(f"/api/staff/users/{farmer.me['id']}/moderate", {"action": "WARNING", "category": "conduct"}).status_code, 403)
        self.assertEqual(it.get(f"/api/transactions/{tx}").status_code, 404)            # IT admin does not see deals
        self.assertIn("system", it.get("/api/staff/overview").get_json())
        self.assertEqual(ops.post("/api/staff/members", {"full_name": "x", "username": "xyz", "staff_role": "owner"}).status_code, 403)
        self.assertEqual(it.post("/api/staff/members", {"full_name": "x", "username": "xyz", "staff_role": "owner"}).status_code, 403)
        self.assertEqual(ops.post("/api/staff/plans", {"name": "P", "price_rwf": 1, "period_days": 30}).status_code, 403)

    def test_owner_bootstrap_from_environment(self):
        from backend.app import create_app
        app = create_app({"DATA_DIR": self.tmp, "DATABASE_PATH": str(self.tmp / "t.db"), "EVIDENCE_DIR": self.tmp / "evidence",
                          "SECRET_KEY": "test-secret", "TESTING": True, "STAFF_OWNER_USERNAME": "Donatien",
                          "STAFF_OWNER_PASSWORD": "Owner#Strong2026"})
        r = Api(app).post("/api/staff/login", {"username": "donatien", "password": "Owner#Strong2026"})
        self.assertEqual(r.get_json()["step"], "enroll")


class PasswordResetTests(BaseCase):
    def test_reset_by_email(self):
        f = self.user("farmer", email="farmer@example.com")
        r = Api(self.app).post("/api/auth/reset/request", {"phone": f.phone, "channel": "email"})
        self.assertEqual(r.status_code, 200)
        code = code_from_outbox(self.app, "farmer@example.com")
        anon = Api(self.app)
        self.assertEqual(anon.post("/api/auth/reset/confirm", {"phone": f.phone, "code": "111111", "new_password": "Fresh1234"}).status_code, 400)
        self.assertEqual(anon.post("/api/auth/reset/confirm", {"phone": f.phone, "code": code, "new_password": "Fresh1234"}).status_code, 200)
        self.assertEqual(anon.post("/api/auth/login", {"phone": f.phone, "password": "Fresh1234"}).status_code, 200)
        # the code works once only
        self.assertEqual(Api(self.app).post("/api/auth/reset/confirm", {"phone": f.phone, "code": code, "new_password": "Other1234"}).status_code, 400)

    def test_unknown_phone_gets_the_same_answer(self):
        a = Api(self.app).post("/api/auth/reset/request", {"phone": "0788777777", "channel": "whatsapp"}).get_json()
        self.assertTrue(a["ok"])

    def test_reset_by_whatsapp_with_support_staff(self):
        f = self.user("buyer")
        Api(self.app).post("/api/auth/reset/request", {"phone": f.phone, "channel": "whatsapp"})
        ops = self.make_admin("operations")
        reqs = ops.get("/api/staff/resets").get_json()
        self.assertEqual(len(reqs), 1)
        r = ops.post(f"/api/staff/resets/{reqs[0]['id']}/code").get_json()
        self.assertTrue(r["whatsapp_url"].startswith("https://wa.me/2507"))
        self.assertIn(r["code"], r["whatsapp_url"])
        self.assertEqual(Api(self.app).post("/api/auth/reset/confirm", {"phone": f.phone, "code": r["code"], "new_password": "Whats1234"}).status_code, 200)
        self.assertEqual(ops.get("/api/staff/resets").get_json(), [])

    def test_wrong_codes_lock_the_code(self):
        f = self.user("farmer", email="f2@example.com")
        Api(self.app).post("/api/auth/reset/request", {"phone": f.phone, "channel": "email"})
        code = code_from_outbox(self.app)
        a = Api(self.app)
        for _ in range(5):
            self.assertEqual(a.post("/api/auth/reset/confirm", {"phone": f.phone, "code": "000001", "new_password": "Fresh1234"}).status_code, 400)
        self.assertEqual(a.post("/api/auth/reset/confirm", {"phone": f.phone, "code": code, "new_password": "Fresh1234"}).status_code, 429)


class AccountSettingsTests(BaseCase):
    def test_email_verification_and_email_notifications(self):
        f = self.user("farmer")
        self.assertEqual(f.post("/api/users/me/email/send-code", {"email": "me@example.com"}).status_code, 200)
        self.assertEqual(f.post("/api/users/me/email/verify", {"code": code_from_outbox(self.app)}).status_code, 200)
        me = f.get("/api/auth/me").get_json()["user"]
        self.assertTrue(me["email_verified"])
        # a notification now also goes to the inbox
        buyer = self.user("buyer")
        lst = self.sell_listing(f)
        buyer.post(f"/api/listings/{lst['id']}/book", {"litres": 10})
        self.assertTrue(any(m["to"] == "me@example.com" for m in self.app.config["OUTBOX"][1:]))

    def test_language_and_theme(self):
        f = self.user("farmer")
        self.assertEqual(f.patch("/api/users/me/settings", {"language": "rw", "theme": "night"}).status_code, 200)
        me = f.get("/api/auth/me").get_json()["user"]
        self.assertEqual((me["language"], me["theme"]), ("rw", "night"))
        self.assertEqual(f.patch("/api/users/me/settings", {"theme": "blue"}).status_code, 422)

    def test_deactivate_then_login_reactivates(self):
        f = self.user("farmer")
        self.assertEqual(f.post("/api/users/me/deactivate", {"password": "wrong"}).status_code, 403)
        self.assertEqual(f.post("/api/users/me/deactivate", {"password": "Secret123"}).status_code, 200)
        self.assertEqual(f.get("/api/auth/me").status_code, 401)
        r = Api(self.app).post("/api/auth/login", {"phone": f.phone, "password": "Secret123"})
        self.assertEqual(r.status_code, 200)
        self.assertIn("active again", r.get_json()["note"])

    def test_delete_needs_no_open_deals(self):
        f, b = self.user("farmer"), self.user("buyer")
        self.agreed_deal(f, b)
        self.assertEqual(f.post("/api/users/me/delete", {"password": "Secret123", "confirm": "DELETE"}).status_code, 409)
        lonely = self.user("farmer")
        self.sell_listing(lonely)
        self.assertEqual(lonely.post("/api/users/me/delete", {"password": "Secret123", "confirm": "yes"}).status_code, 422)
        self.assertEqual(lonely.post("/api/users/me/delete", {"password": "Secret123", "confirm": "DELETE"}).status_code, 200)
        self.assertEqual(Api(self.app).post("/api/auth/login", {"phone": lonely.phone, "password": "Secret123"}).status_code, 401)
        self.assertEqual(b.get("/api/listings?type=SELL").get_json() and
                         [x for x in b.get("/api/listings?type=SELL").get_json() if x["owner"]["id"] == lonely.me["id"]], [])

    def test_registration_records_account_kind_and_policy_version(self):
        b = self.user("buyer", account_kind="company")
        self.assertEqual(b.me["account_kind"], "company")
        c = self.user("coop_admin")
        self.assertEqual(c.me["account_kind"], "cooperative")
        from backend.database import connect
        con = connect(str(self.tmp / "t.db"))
        self.assertEqual(con.execute("SELECT policy_version FROM users WHERE phone=?", ("+250" + b.phone[1:],)).fetchone()[0], "1.0")
        con.close()

    def test_profile_photos_hidden_until_enabled(self):
        f = self.user("farmer")
        r = f.upload("/api/users/me/photo", None, data=jpeg("face"))
        self.assertEqual(r.status_code, 404)
        self.app.config["PROFILE_PHOTOS_ENABLED"] = True
        self.assertEqual(f.upload("/api/users/me/photo", None, data=jpeg("face")).status_code, 200)
        self.assertEqual(f.get(f"/api/users/{f.me['id']}/photo").status_code, 200)


class VerificationTests(BaseCase):
    def test_personal_and_company_documents(self):
        ops = self.make_admin("operations")
        f = self.user("farmer")
        # personal users cannot pick company documents; ID needs a number
        r = f.upload("/api/users/me/documents", None, data=jpeg("rdb"), doc_type="company_registration")
        self.assertEqual(r.status_code, 422)
        self.assertEqual(f.upload("/api/users/me/documents", None, data=jpeg("id"), doc_type="national_id").status_code, 422)
        self.approve_doc(ops, f)
        self.assertTrue(f.get("/api/auth/me").get_json()["user"]["is_verified"])
        # the user sees only the last 4 digits; staff see the full number
        self.assertTrue(f.get("/api/users/me/documents").get_json()[0]["doc_number"].startswith("****"))
        detail = ops.get(f"/api/staff/users/{f.me['id']}").get_json()
        self.assertEqual(detail["documents"][0]["doc_number"], "1199780012345678")
        company = self.user("buyer", account_kind="company")
        r = company.upload("/api/users/me/documents", None, data=jpeg("rdb"), doc_type="company_registration")
        self.assertEqual(r.status_code, 201)
        pid = r.get_json()["id"]
        self.assertEqual(ops.post(f"/api/staff/docs/{pid}/review", {"approve": False}).status_code, 422)  # reason needed
        self.assertEqual(ops.post(f"/api/staff/docs/{pid}/review", {"approve": False, "note": "Blurred"}).status_code, 200)
        self.assertFalse(company.get("/api/auth/me").get_json()["user"]["is_verified"])


class CommunityTests(BaseCase):
    def test_follow_and_get_notified_of_new_posts(self):
        farmer, buyer = self.user("farmer", "Alice Uwase"), self.user("buyer")
        self.assertEqual(buyer.post(f"/api/users/{farmer.me['id']}/follow").status_code, 200)
        self.assertEqual(buyer.post(f"/api/users/{buyer.me['id']}/follow").status_code, 409)
        lst = self.sell_listing(farmer, litres=55)
        notes = buyer.get("/api/notifications").get_json()
        self.assertTrue(any("Alice Uwase posted" in n["message"] and lst["id"] in n["link"] for n in notes))
        self.assertEqual(len(buyer.get("/api/users/me/following").get_json()), 1)
        buyer.delete(f"/api/users/{farmer.me['id']}/follow")
        self.assertEqual(buyer.get("/api/users/me/following").get_json(), [])

    def _accepted_deal(self):
        farmer, buyer = self.user("farmer"), self.user("buyer")
        tx = self.agreed_deal(farmer, buyer, litres=20)
        buyer.post(f"/api/transactions/{tx}/transport/self")
        ev = self.photo(buyer, tx)
        buyer.post(f"/api/transactions/{tx}/quality", {"stage": "PICKUP", "evidence_id": ev, "reading_sg": 1.029})
        buyer.post(f"/api/transactions/{tx}/arrived")
        ev = self.photo(buyer, tx)
        buyer.post(f"/api/transactions/{tx}/quality", {"stage": "ARRIVAL", "evidence_id": ev, "reading_sg": 1.03})
        self.assertEqual(buyer.post(f"/api/transactions/{tx}/decision", {"decision": "accept", "accepted_litres": 20}).status_code, 200)
        return farmer, buyer, tx

    def test_feedback_between_deal_participants(self):
        farmer, buyer = self.user("farmer"), self.user("buyer")
        tx = self.agreed_deal(farmer, buyer)
        self.assertEqual(buyer.post(f"/api/transactions/{tx}/feedback", {"to_user": farmer.me["id"], "stars": 5}).status_code, 409)
        farmer, buyer, tx = self._accepted_deal()
        r = buyer.post(f"/api/transactions/{tx}/feedback", {"to_user": farmer.me["id"], "stars": 4, "comment": "Clean cans"})
        self.assertEqual(r.status_code, 201, r.get_json())
        self.assertEqual(buyer.post(f"/api/transactions/{tx}/feedback", {"to_user": farmer.me["id"], "stars": 1}).status_code, 409)
        self.assertEqual(buyer.post(f"/api/transactions/{tx}/feedback", {"to_user": buyer.me["id"], "stars": 5}).status_code, 422)
        outsider = self.user("buyer")
        self.assertEqual(outsider.post(f"/api/transactions/{tx}/feedback", {"to_user": farmer.me["id"], "stars": 1}).status_code, 404)
        p = outsider.get(f"/api/users/{farmer.me['id']}/profile").get_json()
        self.assertEqual((p["rating"]["average"], p["rating"]["count"]), (4.0, 1))
        self.assertEqual(p["comments"][0]["comment"], "Clean cans")

    def test_website_feedback_and_staff_reply(self):
        f = self.user("farmer")
        self.assertEqual(f.post("/api/feedback", {"kind": "rating"}).status_code, 422)
        self.assertEqual(f.post("/api/feedback", {"kind": "rating", "stars": 5}).status_code, 201)
        fid = f.post("/api/feedback", {"kind": "claim", "message": "I lost a sale when the site was down"}).get_json()["id"]
        ops = self.make_admin("operations")
        data = ops.get("/api/staff/feedback").get_json()
        self.assertEqual(data["site_rating"]["average"], 5.0)
        self.assertEqual(ops.post(f"/api/staff/feedback/{fid}", {"status": "CLOSED", "staff_note": "We are sorry; fixed."}).status_code, 200)
        self.assertEqual(f.get("/api/feedback/mine").get_json()[0]["staff_note"], "We are sorry; fixed.")
        it = self.make_admin("it_admin")
        self.assertEqual(it.get("/api/staff/feedback").get_json()["items"], [])  # IT sees bug reports only

    def test_buy_request_partial_offer_leaves_the_rest_open(self):
        farmer, buyer = self.user("farmer"), self.user("buyer")
        r = buyer.post("/api/listings", {"listing_type": "BUY", "litres": 100, "price_per_litre": 350, "location_name": "Plant gate"})
        lid = r.get_json()["id"]
        self.assertEqual(farmer.post(f"/api/listings/{lid}/book", {"litres": 120}).status_code, 409)  # more than requested
        tx = farmer.post(f"/api/listings/{lid}/book", {"litres": 60}).get_json()["id"]
        self.assertEqual(buyer.post(f"/api/transactions/{tx}/confirm").status_code, 200)
        self.assertEqual(buyer.get(f"/api/listings/{lid}").get_json()["litres_remaining"], 40)


class EnforcementTests(BaseCase):
    def test_report_uphold_with_strike_suspends_and_user_can_appeal(self):
        farmer, buyer = self.user("farmer"), self.user("buyer")
        lst = self.sell_listing(farmer)
        r = buyer.post("/api/reports", {"listing_id": lst["id"], "category": "booked_milk_sold_elsewhere", "description": "Sold my booked milk to another buyer"})
        self.assertEqual(r.status_code, 201, r.get_json())
        reviewer = self.make_admin("dispute_reviewer")
        rep = reviewer.get("/api/staff/reports").get_json()[0]
        r = reviewer.post(f"/api/staff/reports/{rep['id']}/decide", {"uphold": True, "note": "Confirmed by both phone calls", "action": "SUSPENSION",
                                                                   "category": "conduct", "days": 7, "strike": True})
        self.assertEqual(r.get_json()["enforcement"]["strikes"], 1)
        self.assertEqual(farmer.get("/api/auth/me").status_code, 401)
        login = Api(self.app).post("/api/auth/login", {"phone": farmer.phone, "password": "Secret123"})
        self.assertEqual(login.status_code, 403)
        body = login.get_json()
        self.assertEqual(body["code"], "ACCOUNT_SUSPENDED")
        self.assertIn("Code of Conduct", body["error"])
        self.assertNotIn("phone calls", body["error"])  # internal notes are not shown
        # appeal with phone + password
        self.assertEqual(Api(self.app).post("/api/appeals", {"phone": farmer.phone, "password": "bad", "message": "x" * 30}).status_code, 401)
        self.assertEqual(Api(self.app).post("/api/appeals", {"phone": farmer.phone, "password": "Secret123", "message": "I never sold it. The buyer did not come on time and asked me to sell it."}).status_code, 201)
        ap = reviewer.get("/api/staff/appeals").get_json()[0]
        self.assertEqual(reviewer.post(f"/api/staff/appeals/{ap['id']}/decide", {"accept": True, "note": "Buyer messages show he cancelled"}).status_code, 200)
        self.assertEqual(Api(self.app).post("/api/auth/login", {"phone": farmer.phone, "password": "Secret123"}).status_code, 200)
        self.assertEqual(reviewer.get(f"/api/staff/users/{farmer.me['id']}").get_json()["strikes"], 0)

    def test_three_strikes_ban(self):
        f = self.user("farmer")
        rev = self.make_admin("dispute_reviewer")
        for i in range(3):
            r = rev.post(f"/api/staff/users/{f.me['id']}/moderate", {"action": "WARNING", "category": "terms", "strike": True})
            self.assertEqual(r.status_code, 200, r.get_json())
        self.assertTrue(r.get_json()["auto_ban"])
        login = Api(self.app).post("/api/auth/login", {"phone": f.phone, "password": "Secret123"})
        self.assertEqual(login.get_json()["code"], "ACCOUNT_BANNED")

    def test_suspension_ends_by_itself(self):
        f = self.user("farmer")
        ops = self.make_admin("operations")
        self.assertEqual(ops.post(f"/api/staff/users/{f.me['id']}/moderate", {"action": "BAN", "category": "conduct", "note": "x"}).status_code, 403)
        ops.post(f"/api/staff/users/{f.me['id']}/moderate", {"action": "SUSPENSION", "category": "conduct", "days": 3, "note": "Rude"})
        self.assertEqual(Api(self.app).post("/api/auth/login", {"phone": f.phone, "password": "Secret123"}).status_code, 403)
        later = datetime.now(timezone.utc) + timedelta(days=3, minutes=1)
        common.set_clock(lambda: later)
        self.assertEqual(Api(self.app).post("/api/auth/login", {"phone": f.phone, "password": "Secret123"}).status_code, 200)

    def test_moderation_history_cannot_be_edited(self):
        import sqlite3
        f = self.user("farmer")
        self.make_admin("operations").post(f"/api/staff/users/{f.me['id']}/moderate", {"action": "WARNING", "category": "conduct"})
        con = sqlite3.connect(str(self.tmp / "t.db"))
        with self.assertRaises(sqlite3.DatabaseError):
            con.execute("DELETE FROM moderation_actions")
        con.close()


class DealToolsTests(BaseCase):
    def test_delete_only_one_sided_deals(self):
        farmer, buyer = self.user("farmer"), self.user("buyer")
        lst = self.sell_listing(farmer, litres=100)
        tx = buyer.post(f"/api/listings/{lst['id']}/book", {"litres": 30}).get_json()["id"]
        self.assertEqual(buyer.post(f"/api/transactions/{tx}/delete").status_code, 200)
        self.assertEqual(buyer.get("/api/transactions").get_json(), [])
        self.assertEqual(self.tx(farmer, tx)["status"], "CANCELLED")
        self.assertEqual(buyer.get(f"/api/listings/{lst['id']}").get_json()["litres_remaining"], 100)
        agreed = self.agreed_deal(farmer, buyer)
        self.assertEqual(buyer.post(f"/api/transactions/{agreed}/delete").status_code, 409)

    def test_export_pdf(self):
        farmer, buyer = self.user("farmer"), self.user("buyer")
        tx = self.agreed_deal(farmer, buyer)
        r = buyer.get(f"/api/transactions/{tx}/export.pdf")
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.mimetype, "application/pdf")
        self.assertTrue(r.data.startswith(b"%PDF-1.4") and r.data.rstrip().endswith(b"%%EOF"))
        self.assertEqual(self.user("buyer").get(f"/api/transactions/{tx}/export.pdf").status_code, 404)


class SubscriptionTests(BaseCase):
    def test_manual_proof_of_payment(self):
        owner = self.make_admin()
        pid = owner.post("/api/staff/plans", {"name": "Cooperative pilot", "price_rwf": 5000, "period_days": 30, "pay_to": "MoMo Pay 000000"}).get_json()["id"]
        coop = self.user("coop_admin")
        self.assertEqual(len(coop.get("/api/plans").get_json()), 1)
        r = coop.upload("/api/subscriptions", None, data=jpeg("momo"), plan_id=pid, payment_reference="MP123", amount_rwf="5000")
        self.assertEqual(r.status_code, 201, r.get_json())
        self.assertEqual(coop.upload("/api/subscriptions", None, data=jpeg("momo2"), plan_id=pid, payment_reference="MP124", amount_rwf="5000").status_code, 409)
        ops = self.make_admin("operations")
        sid = ops.get("/api/staff/subscriptions").get_json()[0]["id"]
        self.assertEqual(ops.get(f"/api/staff/subscriptions/{sid}/proof").status_code, 200)
        r = ops.post(f"/api/staff/subscriptions/{sid}/decide", {"accept": True})
        self.assertTrue(r.get_json()["paid_until"])
        self.assertEqual(coop.get("/api/subscriptions/mine").get_json()[0]["status"], "ACTIVE")


class AssistantAndPublicTests(BaseCase):
    def test_faq_answers_in_both_languages(self):
        a = Api(self.app)
        en = a.post("/api/assistant", {"message": "How do I get paid?"}).get_json()
        self.assertEqual(en["topic"], "pay")
        rw = a.post("/api/assistant", {"message": "Nibagiwe ijambo ry'ibanga", "lang": "rw"}).get_json()
        self.assertEqual(rw["topic"], "password")
        self.assertIn("kode", rw["answer"])
        unknown = a.post("/api/assistant", {"message": "zzzz qqqq"}).get_json()
        self.assertEqual(unknown["source"], "fallback")

    def test_public_config_and_legal_pages(self):
        c = Api(self.app).get("/api/public/config").get_json()
        self.assertEqual((c["policy_version"], c["policy_date"]), ("1.0", "2026-11-29"))
        page = self.app.test_client().get("/legal.html").get_data(as_text=True)
        for anchor in ('id="privacy"', 'id="terms"', 'id="conduct"', 'id="roles"', 'id="enforcement"', 'id="cookies"', 'id="staff"'):
            self.assertIn(anchor, page)
        self.assertIn("29 November 2026", page)
        self.assertNotIn("Keep a list of the farmers who supplied each lot", page)   # 5.4.3 removed
        self.assertIn("3 months", page)
        self.assertEqual(self.app.test_client().get("/staff.html").status_code, 200)


class RetentionTests(BaseCase):
    def test_dry_run_changes_nothing_and_apply_anonymises(self):
        import scripts.retention as R
        from backend.database import connect
        f = self.user("farmer")
        f.post("/api/users/me/delete", {"password": "Secret123", "confirm": "DELETE"})
        con = connect(str(self.tmp / "t.db"))
        con.execute("UPDATE users SET closed_at='2020-01-01T00:00:00Z' WHERE account_status='closed'")
        con.close()
        out = R.run(apply=False, cfg=self.app.config)
        self.assertEqual(out["accounts_anonymised"], 1)
        con = connect(str(self.tmp / "t.db"))
        self.assertNotEqual(con.execute("SELECT full_name FROM users WHERE account_status='closed'").fetchone()[0], "Deleted user")
        con.close()
        R.run(apply=True, cfg=self.app.config)
        con = connect(str(self.tmp / "t.db"))
        self.assertEqual(con.execute("SELECT full_name FROM users WHERE account_status='closed'").fetchone()[0], "Deleted user")
        con.close()
        self.assertTrue(self.make_admin().get("/api/admin/audit/verify").get_json()["ok"])

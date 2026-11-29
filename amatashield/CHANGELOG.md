# Changelog

## 1.2.0 - 29 November 2026 (owner's handwritten change list)
Accounts and security
- Password reset by email code or WhatsApp-assisted code; email verification; notifications by email.
- Settings: language (English/Kinyarwanda), theme (light/night), email notifications, change password.
- Deactivate (log in again to reactivate) or delete the account (no open deals; retention rules apply).
- Hidden staff sign-in (three dots): name + 12-character strong password + authenticator-app or email code.
- Staff roles: owner, IT admin, operations (support), dispute reviewer / lawyer, external legal adviser.
- Owner account can be created from Render environment variables (no shell needed).
Trust and community
- Follow users; notification when they post a listing. Public profiles with ratings and comments.
- Feedback after a deal (rate buyer, seller, driver); website rating, bug reports, ideas, complaints, claims.
- Reports (fake user, scam, fake listing, booked milk sold elsewhere, harassment); strikes; 3 strikes = ban.
- Suspended users see which document they did not follow and can appeal; appeals reviewed by staff.
- Verification documents: ID number + photo for personal users; legal operation documents for companies/cooperatives.
Deals
- Delete a one-sided deal from your list. Export a deal as PDF or PNG. Clear "book part / offer up to" wording.
Content
- Kinyarwanda interface for all buttons and labels. Help chat (FAQ in English and Kinyarwanda, Gemini fallback).
- Legal pages: Privacy Policy v1.0 (29 Nov 2026) with retention 3 months / 1 year / 10 days, Terms, Code of
  Conduct, role agreements (5.3.5 and 5.3.6 kept, 5.4.3 removed, 5.8 discipline for students and volunteers),
  enforcement (follow-up time depends on the case), cookies page, who runs AmataShield.
- Pilot subscriptions with manual proof of payment accepted by staff.
Later switches (built, off): profile photos (PROFILE_PHOTOS_ENABLED), retention script (RETENTION_ENABLED).
Fixes
- Demo listing links (IDs like L-DEMO0003) now open; `.env` comments no longer become values.
Deployment
- render.yaml blueprint, gunicorn, proxy-aware login throttling, demo data on an empty disk (LOAD_SAMPLE_DATA).

## 1.2.0-r2 - 29 November 2026 (merged with the deployed version)
- Kept the hosting features of the deployed version: Procfile, wsgi.py, .python-version, DEMO_DATA, ADMIN_PHONE /
  ADMIN_PASSWORD (now the owner staff account "admin"), health page with storage mode, HSTS, tolerance for folders
  uploaded to the repository root, scripts/backup.py; create_admin.py now creates staff accounts.
- Staff with a temporary password are blocked from all staff tools until they change it.
- 104 automated tests (11 deployment tests added).

## 1.1.0 - 22 November 2026
Google Maps trip timing and personal pace; 62 automated tests.

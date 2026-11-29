# Deploying AmataShield on Render (with GitHub)

## 1. Put the code on GitHub
1. Unzip `AmataShield_v1.2_deploy.zip`. Inside is one folder `amatashield/` - its contents are the repository.
2. Easiest way to replace the old code in `nizikamwe` (branch `master`): on your computer
   ```bash
   git clone https://github.com/niyonkurudonatien030-a11y/nizikamwe.git
   cd nizikamwe
   git rm -r -q .                         # remove old files (history is kept)
   cp -r ../amatashield/. .               # copy the new files, including hidden ones (.gitignore, .env.example)
   git add -A
   git commit -m "AmataShield 1.2.0"
   git push
   ```
   Without git: on github.com open the repository, delete the old folders, then "Add file > Upload files" and drag the
   *contents* of `amatashield/` (not the folder itself). Check that `render.yaml`, `run.py` and `requirements.txt`
   are at the top level of the repository.
3. Never upload a `.env` file or a `data/` folder.

## Your existing service (nizikamwe.onrender.com)
Nothing to change in Render. Push the new files to `master`; Render rebuilds. Your variables keep working:
`DEMO_DATA=1` refills demo data, and `ADMIN_PHONE` + `ADMIN_PASSWORD` become the owner staff account:
open `/staff.html` (three dots), staff name `admin`, your ADMIN_PASSWORD, add the key to your authenticator app,
then choose a new 12-character password. Check `/api/health` shows `"version": "1.2.0"`.
If the deploy fails, Render > Events > Rollback to this morning's deploy, and send me the log.

## 2. Create or update the Render service
- **New service:** Render > New > Blueprint > choose the repository. Render reads `render.yaml`.
- **Existing service:** Settings > Build & Deploy:
  - Build command: `pip install -r requirements.txt`
  - Start command: `gunicorn run:app --preload --bind 0.0.0.0:$PORT --workers 2 --threads 4 --timeout 120`
  - Health check path: `/api/health`

## 3. Environment variables (Render > Environment)
| Name | Value |
|---|---|
| SECRET_KEY | long random text (Render can generate it) |
| SESSION_COOKIE_SECURE | 1 |
| TRUST_PROXY | 1 |
| STAFF_OWNER_USERNAME | your staff name, e.g. `donatien` |
| STAFF_OWNER_PASSWORD | 12+ characters with a-z, A-Z, 0-9 and a symbol |
| STAFF_OWNER_EMAIL | optional, for email codes |
| LOAD_SAMPLE_DATA | 1 for demos on the free plan, 0 before real users |
| SMTP_HOST, SMTP_PORT, SMTP_USER, SMTP_PASSWORD, MAIL_FROM | for email codes (Gmail: smtp.gmail.com, 587, your address, an App Password) |
| SUPPORT_WHATSAPP, CONTACT_EMAIL, CONTACT_PHONE | shown to users |
| GEMINI_API_KEY, GOOGLE_MAPS_API_KEY | optional |

## 4. First staff sign-in
Open `https://<your-app>.onrender.com/staff.html` (or the three dots at the bottom of the home page), enter the
owner name and password, add the key shown into Google Authenticator / Microsoft Authenticator, type the 6-digit code.
Then create the other staff accounts in Staff console > Staff accounts.

## 5. Data
The free plan has no persistent disk: the database and uploads are erased on every restart and deploy. Before real
users: choose a paid instance, add a Disk mounted at `/var/data`, set `DATA_DIR=/var/data`, set `LOAD_SAMPLE_DATA=0`,
and (when real users come) add a daily Cron Job `python scripts/retention.py --apply` with `RETENTION_ENABLED=1`.

## 6. Rolling back
Render > your service > Events > pick an earlier successful deploy > "Rollback to this deploy".

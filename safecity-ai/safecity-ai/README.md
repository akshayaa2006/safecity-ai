# SafeCity AI – Smart Crime Reporting & Public Safety Management System
B.Tech IT capstone. `frontend/index.html` = working UI demo (runs standalone). `backend/` = Flask REST API with JWT auth, role-based access, audit log, ML classifier.

## Run locally (VS Code)
1. Install Python 3.10+, open this folder in VS Code.
2. Terminal: `python -m venv .venv` then activate (`.venv\Scripts\activate` on Windows, `source .venv/bin/activate` on macOS/Linux).
3. `pip install -r requirements.txt`
4. Copy `.env.example` to `.env` and set `JWT_SECRET`.
5. `cd backend && python app.py` (or press F5, "Flask: SafeCity AI"). Open http://127.0.0.1:5000 for the UI; the API is under `/api`.

## Demo accounts (seeded, hashed)
citizen@demo.in / Citizen@123 · officer@demo.in / Officer@123 · admin@demo.in / Admin@123. Change before any real deployment.

## Try the API
```
curl -X POST localhost:5000/api/auth/login -H "Content-Type: application/json" -d '{"email":"citizen@demo.in","password":"Citizen@123"}'
curl localhost:5000/api/reports -H "Authorization: Bearer <token>"
```
Endpoints: auth/register, auth/login, classify, reports (POST/GET), reports/<id>, status, assign, notes, evidence, notifications, admin/stats, admin/audit, hotspots.

## API keys
Google Maps: put `GOOGLE_MAPS_API_KEY` in `.env`, restrict it by referrer in Google Cloud Console, load the Maps script from the server so the key is not hard-coded. FCM: add Firebase project credentials server-side (placeholder in `.env`). No SMS/police integration exists; SOS only prepares a message the user sends themselves.

## Status / next steps
- Done: schema (10 tables), auth, RBAC, report workflow, classifier + duplicate detection, evidence validation, audit log.
- Not yet: the UI still uses in-browser demo data; connect it by replacing its `S.reports` and login logic with `fetch('/api/...')` calls. OTP email/SMS, rate limiting, Google Maps and FCM are placeholders. The classifier uses a tiny seed set; train on a real labelled dataset and report accuracy.

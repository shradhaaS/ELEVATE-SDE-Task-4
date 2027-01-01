# CredVault Backend (ELEVATE-SDE-Task-3)
**Backend:** Python (Flask)  **Database:** SQLite

## Run
    pip install -r requirements.txt
    python app.py
Runs at http://localhost:5000. Test all APIs with `python test_api.py`.

Default admin: admin / admin (demo only). Set ADMIN_USER, ADMIN_PASSWORD and SECRET_KEY
environment variables before the first run to change them. Login returns a token valid for 1 hour;
send it as `Authorization: Bearer <token>`.

## Endpoints
| Method | Path |
|---|---|
| POST | /api/applications |
| GET | /api/applications/track/:applicationId |
| GET | /api/certificates/verify/:certificateId |
| POST | /api/admin/login |
| GET | /api/admin/applications |
| PATCH | /api/admin/applications/:applicationId/approve |
| PATCH | /api/admin/applications/:applicationId/reject |
| GET | /api/admin/certificates |
| GET | /api/admin/certificates/:certificateId/revoke |

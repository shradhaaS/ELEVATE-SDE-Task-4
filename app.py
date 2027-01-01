import os, re, secrets, sqlite3
from datetime import datetime, timezone
from functools import wraps
from flask import Flask, g, jsonify, request
from flask_cors import CORS
from itsdangerous import BadData, URLSafeTimedSerializer
from werkzeug.security import check_password_hash, generate_password_hash

app = Flask(__name__)
CORS(app)
DB = os.environ.get("DB_PATH", "credvault.db")
signer = URLSafeTimedSerializer(os.environ.get("SECRET_KEY") or secrets.token_hex(32))
FIELDS = ["name", "phone", "gender", "city", "state"]


def now():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def db():
    if "db" not in g:
        g.db = sqlite3.connect(DB)
        g.db.row_factory = sqlite3.Row
    return g.db


@app.teardown_appcontext
def close_db(_):
    if "db" in g:
        g.db.close()


def init_db():
    con = sqlite3.connect(DB)
    con.executescript("""
    CREATE TABLE IF NOT EXISTS applications (
        id INTEGER PRIMARY KEY AUTOINCREMENT, applicationId TEXT UNIQUE,
        name TEXT NOT NULL, phone TEXT NOT NULL, gender TEXT NOT NULL,
        city TEXT NOT NULL, state TEXT NOT NULL,
        status TEXT NOT NULL DEFAULT 'Pending', submittedAt TEXT NOT NULL);
    CREATE TABLE IF NOT EXISTS certificates (
        id INTEGER PRIMARY KEY AUTOINCREMENT, certificateId TEXT UNIQUE,
        applicationId TEXT UNIQUE NOT NULL REFERENCES applications(applicationId),
        issuedOn TEXT NOT NULL, status TEXT NOT NULL DEFAULT 'Valid');
    CREATE TABLE IF NOT EXISTS admins (username TEXT PRIMARY KEY, password TEXT NOT NULL);
    """)
    con.execute("INSERT OR IGNORE INTO admins VALUES (?, ?)",
                (os.environ.get("ADMIN_USER", "admin"),
                 generate_password_hash(os.environ.get("ADMIN_PASSWORD", "admin"))))
    con.commit()
    con.close()


def reply(code, message, **data):
    return jsonify(success=code < 400, message=message, **data), code


def body():
    data = request.get_json(silent=True)
    return data if isinstance(data, dict) else {}


def admin_only(view):
    @wraps(view)
    def wrapper(*args, **kwargs):
        token = request.headers.get("Authorization", "").removeprefix("Bearer ")
        try:
            signer.loads(token, max_age=3600)
        except BadData:
            return reply(401, "Unauthorized")
        return view(*args, **kwargs)
    return wrapper


def find(table, column, value):
    # table and column are fixed strings from this file, never user input
    return db().execute(f"SELECT * FROM {table} WHERE {column} = ?", (value,)).fetchone()


@app.post("/api/applications")
def create_application():
    data = body()
    values = [str(data.get(f) or "").strip() for f in FIELDS]
    missing = [f for f, v in zip(FIELDS, values) if not v]
    if missing:
        return reply(400, "Missing fields: " + ", ".join(missing))
    if not re.fullmatch(r"[0-9]{10}", values[1]):
        return reply(400, "Phone must be 10 digits")
    with db() as con:
        row = con.execute("INSERT INTO applications (name, phone, gender, city, state, submittedAt) "
                          "VALUES (?, ?, ?, ?, ?, ?)", (*values, now()))
        app_id = f"APP-{row.lastrowid:04d}"
        con.execute("UPDATE applications SET applicationId = ? WHERE id = ?", (app_id, row.lastrowid))
    return reply(201, "Application submitted successfully", applicationId=app_id, status="Pending")


@app.get("/api/applications/track/<application_id>")
def track(application_id):
    a = find("applications", "applicationId", application_id)
    if not a:
        return reply(404, "Application not found")
    return reply(200, "Application found",
                 **{k: a[k] for k in ("applicationId", "name", "status", "submittedAt")})


@app.get("/api/certificates/verify/<certificate_id>")
def verify(certificate_id):
    c = find("certificates", "certificateId", certificate_id)
    if not c:
        return reply(404, "Certificate not found")
    a = find("applications", "applicationId", c["applicationId"])
    return reply(200, "Certificate found", certificateId=c["certificateId"], name=a["name"],
                 phone=a["phone"], issuedOn=c["issuedOn"], status=c["status"])


@app.post("/api/admin/login")
def login():
    data = body()
    admin = find("admins", "username", str(data.get("username", "")))
    if not admin or not check_password_hash(admin["password"], str(data.get("password", ""))):
        return reply(401, "Invalid login")
    return reply(200, "Login successful", token=signer.dumps(admin["username"]))


@app.get("/api/admin/applications")
@admin_only
def list_applications():
    rows = db().execute("SELECT applicationId, name, phone, gender, city, state, status, submittedAt "
                        "FROM applications ORDER BY id")
    return reply(200, "Applications", applications=[dict(r) for r in rows])


def set_status(application_id, status):
    # Only a Pending application can change, so it can't be approved twice
    changed = db().execute("UPDATE applications SET status = ? WHERE applicationId = ? AND status = 'Pending'",
                           (status, application_id)).rowcount
    if changed:
        return None
    if not find("applications", "applicationId", application_id):
        return reply(404, "Application not found")
    return reply(409, "Application was already processed")


@app.patch("/api/admin/applications/<application_id>/approve")
@admin_only
def approve(application_id):
    with db() as con:
        error = set_status(application_id, "Approved")
        if error:
            return error
        row = con.execute("INSERT INTO certificates (applicationId, issuedOn) VALUES (?, ?)",
                          (application_id, now()))
        cert_id = f"CERT-{row.lastrowid:04d}"
        con.execute("UPDATE certificates SET certificateId = ? WHERE id = ?", (cert_id, row.lastrowid))
    return reply(200, "Application approved", certificateId=cert_id)


@app.patch("/api/admin/applications/<application_id>/reject")
@admin_only
def reject(application_id):
    with db():
        error = set_status(application_id, "Rejected")
    return error or reply(200, "Application rejected", reason=body().get("reason"))


@app.get("/api/admin/certificates")
@admin_only
def list_certificates():
    rows = db().execute("SELECT certificateId, applicationId, issuedOn, status FROM certificates ORDER BY id")
    return reply(200, "Certificates", certificates=[dict(r) for r in rows])


# GET is what the SRS asks for, although PATCH would normally be used to change data
@app.get("/api/admin/certificates/<certificate_id>/revoke")
@admin_only
def revoke(certificate_id):
    with db() as con:
        changed = con.execute("UPDATE certificates SET status = 'Revoked' WHERE certificateId = ?",
                              (certificate_id,)).rowcount
    if not changed:
        return reply(404, "Certificate not found")
    return reply(200, "Certificate revoked")


init_db()

if __name__ == "__main__":
    app.run(port=5000)

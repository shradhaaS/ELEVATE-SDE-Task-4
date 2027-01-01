import os, tempfile
os.environ["DB_PATH"] = os.path.join(tempfile.mkdtemp(), "test.db")
from app import app

c = app.test_client()

def check(label, res, code):
    print("PASS" if res.status_code == code else "FAIL", res.status_code, label)
    assert res.status_code == code
    return res.get_json()

person = dict(name="Test User", phone="9000000000", gender="Female", city="Jaipur", state="Rajasthan")
check("empty request", c.post("/api/applications", json={}), 400)
a = check("request", c.post("/api/applications", json=person), 201)["applicationId"]
b = check("second request", c.post("/api/applications", json=person), 201)["applicationId"]
check("track", c.get(f"/api/applications/track/{a}"), 200)
check("track unknown", c.get("/api/applications/track/APP-9999"), 404)
check("no token", c.get("/api/admin/applications"), 401)
check("bad login", c.post("/api/admin/login", json={"username": "admin", "password": "x"}), 401)
t = check("login", c.post("/api/admin/login", json={"username": "admin", "password": "admin"}), 200)["token"]
h = {"Authorization": f"Bearer {t}"}
check("list applications", c.get("/api/admin/applications", headers=h), 200)
cert = check("approve", c.patch(f"/api/admin/applications/{a}/approve", headers=h), 200)["certificateId"]
check("approve twice", c.patch(f"/api/admin/applications/{a}/approve", headers=h), 409)
check("reject", c.patch(f"/api/admin/applications/{b}/reject", headers=h), 200)
check("list certificates", c.get("/api/admin/certificates", headers=h), 200)
check("revoke", c.get(f"/api/admin/certificates/{cert}/revoke", headers=h), 200)
assert check("verify", c.get(f"/api/certificates/verify/{cert}"), 200)["status"] == "Revoked"
assert check("application unchanged", c.get(f"/api/applications/track/{a}"), 200)["status"] == "Approved"

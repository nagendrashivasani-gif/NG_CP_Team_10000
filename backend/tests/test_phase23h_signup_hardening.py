import os
import tempfile
from fastapi.testclient import TestClient

import app.database as db_mod
from app.main import app


def _setup_db():
    fd, path = tempfile.mkstemp(suffix=".db")
    os.close(fd)
    orig_db = db_mod.DB_PATH
    orig_force = os.environ.get("SKILL_ORBIT_FORCE_SQLITE")
    os.environ["SKILL_ORBIT_FORCE_SQLITE"] = "1"
    db_mod.DB_PATH = path
    db_mod.init_db()
    conn = db_mod.get_connection()
    return conn, path, orig_db, orig_force


def _teardown_db(conn, path, orig_db, orig_force):
    conn.close()
    db_mod.DB_PATH = orig_db
    if orig_force is None:
        os.environ.pop("SKILL_ORBIT_FORCE_SQLITE", None)
    else:
        os.environ["SKILL_ORBIT_FORCE_SQLITE"] = orig_force
    if os.path.exists(path):
        os.remove(path)


def test_public_signup_forces_student_role_and_protects_admin_routes():
    conn, path, orig_db, orig_force = _setup_db()
    prev_strict = os.environ.get("SKILL_ORBIT_STRICT_ADMIN_AUTH")
    os.environ["SKILL_ORBIT_STRICT_ADMIN_AUTH"] = "true"
    try:
        client = TestClient(app)

        # 1. Signup without a role -> creates student
        r1 = client.post(
            "/api/auth/signup",
            json={
                "full_name": "No Role User",
                "mobile": "9100000001",
                "email": "norole@test.in",
                "password": "Password@123",
            },
        )
        assert r1.status_code == 201
        assert r1.json()["user"]["role"] == "student"

        # 2. Signup attempting role="admin" -> still creates student
        r2 = client.post(
            "/api/auth/signup",
            json={
                "full_name": "Attempt Admin",
                "mobile": "9100000002",
                "email": "tryadmin@test.in",
                "role": "admin",
                "password": "Password@123",
            },
        )
        assert r2.status_code == 201
        assert r2.json()["user"]["role"] == "student"
        escalated_tok = r2.json()["token"]

        # 3. Signup with role="student" -> creates student
        r3 = client.post(
            "/api/auth/signup",
            json={
                "full_name": "Explicit Student",
                "mobile": "9100000003",
                "email": "explicitstu@test.in",
                "role": "student",
                "password": "Password@123",
            },
        )
        assert r3.status_code == 201
        assert r3.json()["user"]["role"] == "student"

        # 4. Existing OTP verification flow works
        otp_req = client.post("/api/auth/otp/request", json={"target": "otpuser@test.in", "purpose": "signup_verify"})
        assert otp_req.status_code == 200
        otp_code = conn.execute(
            "SELECT otp_code FROM otp_codes WHERE target = 'otpuser@test.in' AND purpose = 'signup_verify' ORDER BY id DESC LIMIT 1"
        ).fetchone()["otp_code"]
        otp_ver = client.post(
            "/api/auth/otp/verify",
            json={"target": "otpuser@test.in", "otp_code": otp_code, "purpose": "signup_verify"},
        )
        assert otp_ver.status_code == 200 and otp_ver.json()["verified"] is True

        # 5. Existing student login works
        login_res = client.post(
            "/api/auth/login",
            json={"email": "tryadmin@test.in", "password": "Password@123"},
        )
        assert login_res.status_code == 200
        assert login_res.json()["user"]["role"] == "student"

        # 6. Admin-protected endpoints still reject unauthorized/student requests
        assert client.get("/api/admin/sources/health").status_code == 401
        assert (
            client.get(
                "/api/admin/sources/health",
                headers={"Authorization": f"Bearer {escalated_tok}"},
            ).status_code
            == 403
        )
        assert (
            client.get(
                "/api/opportunities?approval_status=Pending",
                headers={"Authorization": f"Bearer {escalated_tok}"},
            ).status_code
            == 403
        )
    finally:
        if prev_strict is None:
            os.environ.pop("SKILL_ORBIT_STRICT_ADMIN_AUTH", None)
        else:
            os.environ["SKILL_ORBIT_STRICT_ADMIN_AUTH"] = prev_strict
        _teardown_db(conn, path, orig_db, orig_force)

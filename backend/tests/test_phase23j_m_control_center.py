import os
import smtplib
import tempfile
from fastapi.testclient import TestClient

import app.database as db_mod
from app.auth import create_session, hash_password
from app.main import app
from app.services import email_service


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


def test_admin_student_management_overview_and_registration_notifications(monkeypatch):
    email_service.reset_email_state_for_tests()
    conn, path, orig_db, orig_force = _setup_db()
    prev_strict = os.environ.get("SKILL_ORBIT_STRICT_ADMIN_AUTH")
    os.environ["SKILL_ORBIT_STRICT_ADMIN_AUTH"] = "true"
    monkeypatch.setenv("ADMIN_ALERT_EMAIL", "admin@skillorbit.local")
    monkeypatch.setenv("SMTP_HOST", "smtp.example.local")
    monkeypatch.setenv("SMTP_USERNAME", "bot@skillorbit.local")
    monkeypatch.setenv("SMTP_PASSWORD", "secret")

    sent_emails = []

    class DummySMTP:
        def __init__(self, host, port, timeout=10):
            pass

        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def starttls(self, context=None):
            pass

        def login(self, user, password):
            pass

        def send_message(self, msg):
            sent_emails.append(msg)

    monkeypatch.setattr(smtplib, "SMTP", DummySMTP)

    try:
        conn.execute(
            "INSERT INTO users (full_name, mobile, email, college_name, role, password_hash, created_at, updated_at) "
            "VALUES ('Admin User', '9000000000', 'admin23j@test.in', 'HQ', 'admin', ?, '2026-12-17', '2026-12-17')",
            (hash_password("Admin@123"),),
        )
        conn.commit()
        adm_id = conn.execute("SELECT id FROM users WHERE email = 'admin23j@test.in'").fetchone()["id"]
        adm_hdr = {"Authorization": f"Bearer {create_session(conn, adm_id)}"}

        client = TestClient(app)

        # 1. Signup OTP + Registration creates student, admin notification, and mocked admin email
        otp_req = client.post("/api/auth/otp/request", json={"target": "priya23k@test.in", "purpose": "signup_verify"})
        assert otp_req.status_code == 200
        otp_code = conn.execute(
            "SELECT otp_code FROM otp_codes WHERE target = 'priya23k@test.in' ORDER BY id DESC LIMIT 1"
        ).fetchone()["otp_code"]
        assert (
            client.post(
                "/api/auth/otp/verify",
                json={"target": "priya23k@test.in", "otp_code": otp_code, "purpose": "signup_verify"},
            ).status_code
            == 200
        )

        signup_res = client.post(
            "/api/auth/signup",
            json={
                "full_name": "Priya Student",
                "mobile": "9876543210",
                "email": "priya23k@test.in",
                "college_name": "NIT Trichy",
                "role": "admin",  # must still force student
                "password": "Password@123",
            },
        )
        assert signup_res.status_code == 201
        stu_data = signup_res.json()["user"]
        assert stu_data["role"] == "student"
        stu_id = stu_data["id"]
        stu_hdr = {"Authorization": f"Bearer {signup_res.json()['token']}"}

        # 2. Student cannot access any admin control center endpoint
        assert client.get("/api/admin/overview").status_code == 401
        assert client.get("/api/admin/overview", headers=stu_hdr).status_code == 403
        assert client.get("/api/admin/students", headers=stu_hdr).status_code == 403
        assert client.get(f"/api/admin/students/{stu_id}", headers=stu_hdr).status_code == 403
        assert client.get("/api/admin/notifications", headers=stu_hdr).status_code == 403

        # 3. Admin overview returns real counts
        ov = client.get("/api/admin/overview", headers=adm_hdr)
        assert ov.status_code == 200
        assert ov.json()["total_students"] == 1
        assert ov.json()["unread_admin_notifications"] >= 1

        # 4. Admin student list & detail never expose password_hash or secrets
        st_list = client.get("/api/admin/students?q=Priya", headers=adm_hdr)
        assert st_list.status_code == 200
        assert st_list.json()["total"] == 1
        item = st_list.json()["items"][0]
        assert item["email"] == "priya23k@test.in"
        assert item["course_branch"] == "Not provided"
        assert "password_hash" not in item

        assert client.get(f"/api/admin/students/{stu_id}", headers=adm_hdr).status_code == 200
        assert client.get(f"/api/admin/students/{stu_id}/registrations", headers=adm_hdr).status_code == 200
        assert client.get(f"/api/admin/students/{stu_id}/achievements", headers=adm_hdr).status_code == 200

        # 5. Admin notification center shows New Student Registration and supports read-all
        notifs = client.get("/api/admin/notifications?category=Student+Registration", headers=adm_hdr)
        assert notifs.status_code == 200
        assert notifs.json()["total"] == 1
        assert notifs.json()["items"][0]["title"] == "New Student Registration"

        read_all = client.post("/api/admin/notifications/read-all", headers=adm_hdr)
        assert read_all.status_code == 200
        notifs_after = client.get("/api/admin/notifications", headers=adm_hdr)
        assert notifs_after.json()["unread_count"] == 0

        # Mocked SMTP delivered OTP + Welcome + Admin New Student Registration alert
        assert len(sent_emails) >= 3
    finally:
        email_service.reset_email_state_for_tests()
        if prev_strict is None:
            os.environ.pop("SKILL_ORBIT_STRICT_ADMIN_AUTH", None)
        else:
            os.environ["SKILL_ORBIT_STRICT_ADMIN_AUTH"] = prev_strict
        _teardown_db(conn, path, orig_db, orig_force)

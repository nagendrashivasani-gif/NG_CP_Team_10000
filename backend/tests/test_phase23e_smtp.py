import os
import smtplib
import tempfile
from datetime import datetime, timedelta, timezone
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


def test_smtp_config_validation_missing_and_valid(monkeypatch):
    monkeypatch.delenv("SMTP_HOST", raising=False)
    monkeypatch.delenv("SMTP_USERNAME", raising=False)
    monkeypatch.delenv("SMTP_USER", raising=False)
    monkeypatch.delenv("SMTP_PASSWORD", raising=False)
    missing = email_service.validate_smtp_config()
    assert missing["configured"] is False
    assert "SMTP_HOST" in missing["missing"]

    monkeypatch.setenv("SMTP_HOST", "smtp.example.local")
    monkeypatch.setenv("SMTP_PORT", "587")
    monkeypatch.setenv("SMTP_USERNAME", "mailer@skillorbit.local")
    monkeypatch.setenv("SMTP_PASSWORD", "super-secret-pass")
    monkeypatch.setenv("SMTP_FROM_EMAIL", "noreply@skillorbit.local")
    monkeypatch.setenv("SMTP_USE_TLS", "true")
    valid = email_service.validate_smtp_config()
    assert valid["configured"] is True
    assert valid["use_tls"] is True
    assert valid["password_set"] is True
    assert "super-secret-pass" not in str(valid)


def test_mocked_smtp_html_alternatives_retry_and_auth_failure(monkeypatch):
    email_service.reset_email_state_for_tests()
    monkeypatch.setenv("SMTP_HOST", "smtp.example.local")
    monkeypatch.setenv("SMTP_PORT", "587")
    monkeypatch.setenv("SMTP_USERNAME", "mailer@skillorbit.local")
    monkeypatch.setenv("SMTP_PASSWORD", "my-smtp-secret")
    monkeypatch.setenv("SMTP_USE_TLS", "true")

    # 1. Transient timeout retries 2 times then succeeds on 3rd attempt
    attempts = {"count": 0}
    sent = []

    class FlakySMTP:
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
            attempts["count"] += 1
            if attempts["count"] < 3:
                raise TimeoutError("Simulated transient SMTP timeout")
            sent.append(msg)

    monkeypatch.setattr(smtplib, "SMTP", FlakySMTP)
    res = email_service.send_email(
        "stu@test.local",
        "Test Subject",
        "Line one\nLine two",
        "welcome",
        "user-1",
        sleep_fn=lambda _: None,
    )
    assert res["status"] == "sent"
    assert attempts["count"] == 3
    assert sent[0].is_multipart()  # plain text + HTML alternative

    # 2. Auth failure does NOT retry and redacts password
    auth_attempts = {"count": 0}

    class BadAuthSMTP:
        def __init__(self, host, port, timeout=10):
            pass

        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def starttls(self, context=None):
            pass

        def login(self, user, password):
            auth_attempts["count"] += 1
            raise smtplib.SMTPAuthenticationError(535, b"Auth failed for my-smtp-secret")

    monkeypatch.setattr(smtplib, "SMTP", BadAuthSMTP)
    fail_res = email_service.send_email(
        "stu2@test.local",
        "Subj",
        "Body",
        "welcome",
        "user-2",
        sleep_fn=lambda _: None,
    )
    assert fail_res["status"] == "failed"
    assert auth_attempts["count"] == 1
    assert "my-smtp-secret" not in fail_res["detail"]
    email_service.reset_email_state_for_tests()


def test_welcome_deadline_reminder_and_otp_redaction(monkeypatch):
    email_service.reset_email_state_for_tests()
    monkeypatch.delenv("SMTP_HOST", raising=False)
    conn, path, orig_db, orig_force = _setup_db()
    try:
        conn.execute(
            "INSERT INTO users (full_name, mobile, email, role, password_hash, notifications_enabled, created_at, updated_at) "
            "VALUES ('StuE', '9333333333', 'stue@test.local', 'student', ?, 1, '2026-12-17', '2026-12-17')",
            (hash_password("Pass@123"),),
        )
        conn.execute(
            "INSERT INTO opportunities (opportunity_id, title, organization, company_tier, category, short_description, detailed_description, official_registration_url, source_url, application_deadline, verification_date, status, verification_status, approval_status, content_hash, created_at, updated_at) VALUES "
            "('SKO-CS1', 'Closing Soon Approved', 'Google', 'Tier 1', 'Internships', 's', 'd', 'https://careers.google.com/1', 'https://careers.google.com', '2026-12-20', '2026-12-17', 'Closing Soon', 'Verified', 'Approved', 'h-cs1', '2026-12-17', '2026-12-17'), "
            "('SKO-CL1', 'Closed Approved', 'Google', 'Tier 1', 'Internships', 's', 'd', 'https://careers.google.com/2', 'https://careers.google.com', '2020-01-01', '2026-12-17', 'Closed', 'Verified', 'Approved', 'h-cl1', '2026-12-17', '2026-12-17'), "
            "('SKO-PD1', 'Closing Soon Pending', 'Google', 'Tier 1', 'Internships', 's', 'd', 'https://careers.google.com/3', 'https://careers.google.com', '2026-12-20', '2026-12-17', 'Closing Soon', 'Verified', 'Pending', 'h-pd1', '2026-12-17', '2026-12-17')"
        )
        conn.commit()

        # Duplicate welcome email prevention
        w1 = email_service.send_welcome_email("stue@test.local", "StuE", 1)
        w2 = email_service.send_welcome_email("stue@test.local", "StuE", 1)
        assert w1["status"] == "smtp_not_configured"
        assert w2["status"] == "duplicate_skipped"

        # Deadline reminders only for Approved + Closing Soon, deduplicated on second run
        assert email_service.notify_deadline_reminders(conn) == 1
        assert email_service.notify_deadline_reminders(conn) == 0

        # OTP email never logs plaintext OTP
        email_service.send_otp_email("stue@test.local", "654321", "forgot_password")
        logs = email_service.get_delivery_log()
        assert all("654321" not in str(entry) for entry in logs)

        # Admin alert flood prevention
        monkeypatch.setenv("ADMIN_ALERT_EMAIL", "admin@test.local")
        a1 = email_service.notify_admin_suspicious_verification("Spoofed URL", "run-99")
        a2 = email_service.notify_admin_suspicious_verification("Spoofed URL", "run-99")
        assert a1 is not None and a1["status"] == "smtp_not_configured"
        assert a2 is not None and a2["status"] == "duplicate_skipped"
    finally:
        email_service.reset_email_state_for_tests()
        _teardown_db(conn, path, orig_db, orig_force)


def test_otp_expiry_enumeration_protection_and_admin_email_endpoints():
    email_service.reset_email_state_for_tests()
    conn, path, orig_db, orig_force = _setup_db()
    prev_strict = os.environ.get("SKILL_ORBIT_STRICT_ADMIN_AUTH")
    os.environ["SKILL_ORBIT_STRICT_ADMIN_AUTH"] = "true"
    try:
        conn.execute(
            "INSERT INTO users (full_name, mobile, email, role, password_hash, created_at, updated_at) VALUES "
            "('Stu', '9444444441', 'stu23e@test.in', 'student', ?, '2026-12-17', '2026-12-17'), "
            "('Adm', '9444444442', 'adm23e@test.in', 'admin', ?, '2026-12-17', '2026-12-17')",
            (hash_password("Pass@123"), hash_password("Pass@123")),
        )
        expired_at = (datetime.now(timezone.utc) - timedelta(minutes=5)).isoformat()
        conn.execute(
            "INSERT INTO otp_codes (user_id, target, otp_code, purpose, expires_at, used, created_at) "
            "VALUES (1, 'stu23e@test.in', '112233', 'forgot_password', ?, 0, ?)",
            (expired_at, expired_at),
        )
        conn.commit()
        stu_id = conn.execute("SELECT id FROM users WHERE email = 'stu23e@test.in'").fetchone()["id"]
        adm_id = conn.execute("SELECT id FROM users WHERE email = 'adm23e@test.in'").fetchone()["id"]
        stu_tok = create_session(conn, stu_id)
        adm_tok = create_session(conn, adm_id)

        client = TestClient(app)

        # Unknown email forgot_password does not leak 404 enumeration
        enum_res = client.post("/api/auth/otp/request", json={"target": "nonexistent@test.in", "purpose": "forgot_password"})
        assert enum_res.status_code == 200

        # Expired OTP rejected
        exp_res = client.post(
            "/api/auth/otp/verify",
            json={"target": "stu23e@test.in", "otp_code": "112233", "purpose": "forgot_password", "new_password": "NewPass@123"},
        )
        assert exp_res.status_code == 400
        assert "expired" in exp_res.json()["detail"].lower()

        # Admin email endpoints require admin Bearer token
        assert client.get("/api/admin/email/status").status_code == 401
        assert client.get("/api/admin/email/status", headers={"Authorization": f"Bearer {stu_tok}"}).status_code == 403
        st_res = client.get("/api/admin/email/status", headers={"Authorization": f"Bearer {adm_tok}"})
        assert st_res.status_code == 200
        assert "smtp" in st_res.json()

        # Signup OTP verification flow (signup_verify -> signup -> login -> /api/auth/me)
        otp_req = client.post("/api/auth/otp/request", json={"target": "newstu@test.in", "purpose": "signup_verify"})
        assert otp_req.status_code == 200
        otp_code = conn.execute(
            "SELECT otp_code FROM otp_codes WHERE target = 'newstu@test.in' AND purpose = 'signup_verify' ORDER BY id DESC LIMIT 1"
        ).fetchone()["otp_code"]
        otp_ver = client.post(
            "/api/auth/otp/verify",
            json={"target": "newstu@test.in", "otp_code": otp_code, "purpose": "signup_verify"},
        )
        assert otp_ver.status_code == 200 and otp_ver.json()["verified"] is True
        signup_res = client.post(
            "/api/auth/signup",
            json={
                "full_name": "New Student",
                "mobile": "9888888888",
                "email": "newstu@test.in",
                "college_name": "NIT",
                "role": "student",
                "password": "StrongPass@123",
            },
        )
        assert signup_res.status_code == 201
        tok = signup_res.json()["token"]
        me_res = client.get("/api/auth/me", headers={"Authorization": f"Bearer {tok}"})
        assert me_res.status_code == 200 and me_res.json()["email"] == "newstu@test.in"
    finally:
        email_service.reset_email_state_for_tests()
        if prev_strict is None:
            os.environ.pop("SKILL_ORBIT_STRICT_ADMIN_AUTH", None)
        else:
            os.environ["SKILL_ORBIT_STRICT_ADMIN_AUTH"] = prev_strict
        _teardown_db(conn, path, orig_db, orig_force)

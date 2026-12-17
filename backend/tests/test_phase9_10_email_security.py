import os
import smtplib
import tempfile
from fastapi.testclient import TestClient

import app.database as db_mod
from app.auth import create_session, hash_password
from app.main import app
from app.services import email_service


def test_email_duplicate_prevention_and_mocked_smtp(monkeypatch):
    email_service.reset_email_state_for_tests()
    sent_messages = []

    class DummySMTP:
        def __init__(self, host, port, timeout=10):
            pass

        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def starttls(self):
            pass

        def login(self, user, password):
            pass

        def send_message(self, msg):
            sent_messages.append(msg)

    monkeypatch.setenv("SMTP_HOST", "smtp.example.local")
    monkeypatch.setenv("SMTP_PORT", "587")
    monkeypatch.setenv("SMTP_USER", "bot@skillorbit.local")
    monkeypatch.setenv("SMTP_PASSWORD", "secret")
    monkeypatch.setattr(smtplib, "SMTP", DummySMTP)

    r1 = email_service.send_email("s1@test.local", "Subj", "Body", "opportunity_approved", "SKO-1")
    r2 = email_service.send_email("s1@test.local", "Subj", "Body", "opportunity_approved", "SKO-1")
    assert r1["status"] == "sent"
    assert r2["status"] == "duplicate_skipped"
    assert len(sent_messages) == 1
    email_service.reset_email_state_for_tests()


def test_unapproved_opportunity_never_emails_students(monkeypatch):
    email_service.reset_email_state_for_tests()
    monkeypatch.delenv("SMTP_HOST", raising=False)
    with tempfile.NamedTemporaryFile(suffix=".db", delete=False) as tf:
        temp_db = tf.name

    orig_db_path = db_mod.DB_PATH
    orig_force = os.environ.get("SKILL_ORBIT_FORCE_SQLITE")
    try:
        os.environ["SKILL_ORBIT_FORCE_SQLITE"] = "1"
        db_mod.DB_PATH = temp_db
        db_mod.init_db()
        with db_mod.db_session() as conn:
            conn.execute(
                "INSERT INTO users (full_name, mobile, email, role, password_hash, notifications_enabled, created_at, updated_at) "
                "VALUES ('S1', '9999999991', 's1@test.local', 'student', 'h', 1, '2026-12-17', '2026-12-17')"
            )
            conn.commit()
            pending_opp = {
                "opportunity_id": "SKO-999",
                "title": "Pending Opp",
                "organization": "Google",
                "approval_status": "Pending",
                "official_registration_url": "https://careers.google.com",
            }
            assert email_service.notify_opportunity_approved(conn, pending_opp) == 0
            approved_opp = {**pending_opp, "approval_status": "Approved"}
            assert email_service.notify_opportunity_approved(conn, approved_opp) == 1
    finally:
        email_service.reset_email_state_for_tests()
        db_mod.DB_PATH = orig_db_path
        if orig_force is None:
            os.environ.pop("SKILL_ORBIT_FORCE_SQLITE", None)
        else:
            os.environ["SKILL_ORBIT_FORCE_SQLITE"] = orig_force
        if os.path.exists(temp_db):
            os.remove(temp_db)


def test_otp_rate_limiting_and_security_headers_and_strict_admin(monkeypatch):
    email_service.reset_email_state_for_tests()
    with tempfile.NamedTemporaryFile(suffix=".db", delete=False) as tf:
        temp_db = tf.name

    orig_db_path = db_mod.DB_PATH
    orig_force = os.environ.get("SKILL_ORBIT_FORCE_SQLITE")
    try:
        os.environ["SKILL_ORBIT_FORCE_SQLITE"] = "1"
        db_mod.DB_PATH = temp_db
        db_mod.init_db()
        with db_mod.db_session() as conn:
            conn.execute(
                "INSERT INTO users (full_name, mobile, email, role, password_hash, created_at, updated_at) "
                "VALUES ('Student', '9999999991', 'stu@test.local', 'student', ?, '2026-12-17', '2026-12-17')",
                (hash_password("Pass@123"),),
            )
            conn.execute(
                "INSERT INTO users (full_name, mobile, email, role, password_hash, created_at, updated_at) "
                "VALUES ('Admin', '9999999992', 'adm@test.local', 'admin', ?, '2026-12-17', '2026-12-17')",
                (hash_password("Pass@123"),),
            )
            conn.execute(
                "INSERT INTO opportunities (opportunity_id, title, organization, company_tier, category, "
                "short_description, detailed_description, official_registration_url, source_url, verification_date, "
                "status, verification_status, approval_status, content_hash, created_at, updated_at) "
                "VALUES ('SKO-T1', 'Test Opp', 'Google', 'Tier 1', 'Company Courses', 's', 'd', "
                "'https://careers.google.com', 'https://careers.google.com', '2026-12-17', 'Open', 'Verified', 'Pending', 'h-t1', '2026-12-17', '2026-12-17')"
            )
            stu_id = conn.execute("SELECT id FROM users WHERE email = 'stu@test.local'").fetchone()["id"]
            adm_id = conn.execute("SELECT id FROM users WHERE email = 'adm@test.local'").fetchone()["id"]
            stu_tok = create_session(conn, stu_id)
            adm_tok = create_session(conn, adm_id)

        client = TestClient(app)
        # Security headers
        h_res = client.get("/api/health")
        assert h_res.headers.get("x-content-type-options") == "nosniff"
        assert h_res.headers.get("x-frame-options") == "DENY"

        # OTP rate limit (5 allowed, 6th blocked with 429)
        for _ in range(5):
            r = client.post("/api/auth/otp/request", json={"target": "rate@test.local", "purpose": "change_email"})
            assert r.status_code == 200
        r6 = client.post("/api/auth/otp/request", json={"target": "rate@test.local", "purpose": "change_email"})
        assert r6.status_code == 429

        # Strict admin auth enforcement across approve, reject, engine/run, engine/logs
        monkeypatch.setenv("SKILL_ORBIT_STRICT_ADMIN_AUTH", "true")
        # 1. Missing token -> 401
        assert client.post("/api/opportunities/SKO-T1/approve", json={"admin_notes": "ok"}).status_code == 401
        assert client.post("/api/opportunities/SKO-T1/reject", json={"admin_notes": "no"}).status_code == 401
        assert client.post("/api/engine/run").status_code == 401
        assert client.get("/api/engine/logs").status_code == 401

        # 2. Invalid token -> 401
        bad_hdr = {"Authorization": "Bearer invalid-token-xyz"}
        assert client.post("/api/opportunities/SKO-T1/approve", json={"admin_notes": "ok"}, headers=bad_hdr).status_code == 401
        assert client.get("/api/engine/logs", headers=bad_hdr).status_code == 401

        # 3. Student token -> 403
        stu_hdr = {"Authorization": f"Bearer {stu_tok}"}
        assert client.post("/api/opportunities/SKO-T1/approve", json={"admin_notes": "ok"}, headers=stu_hdr).status_code == 403
        assert client.post("/api/opportunities/SKO-T1/reject", json={"admin_notes": "no"}, headers=stu_hdr).status_code == 403
        assert client.post("/api/engine/run", headers=stu_hdr).status_code == 403
        assert client.get("/api/engine/logs", headers=stu_hdr).status_code == 403

        # 4. Valid admin token -> 200
        adm_hdr = {"Authorization": f"Bearer {adm_tok}"}
        assert client.post("/api/opportunities/SKO-T1/approve", json={"admin_notes": "ok"}, headers=adm_hdr).status_code == 200
        assert client.post("/api/opportunities/SKO-T1/reject", json={"admin_notes": "reverted"}, headers=adm_hdr).status_code == 200
        assert client.post("/api/engine/run", headers=adm_hdr).status_code == 200
        assert client.get("/api/engine/logs", headers=adm_hdr).status_code == 200

        # 5. Student public/authenticated endpoints continue working
        assert client.get("/api/opportunities").status_code == 200
        assert client.get("/api/achievements", headers=stu_hdr).status_code == 200

        # 6. /api/engine/search-preview, POST /api/opportunities, POST /api/opportunities/verify-url protected
        assert client.get("/api/engine/search-preview?query=ai").status_code == 401
        assert client.get("/api/engine/search-preview?query=ai", headers=stu_hdr).status_code == 403

        opp_payload = {
            "title": "Auth Test Program",
            "organization": "Google",
            "official_registration_url": "https://careers.google.com/students/auth-test",
            "source_url": "https://careers.google.com/students/",
        }
        assert client.post("/api/opportunities", json=opp_payload).status_code == 401
        assert client.post("/api/opportunities", json=opp_payload, headers=bad_hdr).status_code == 401
        assert client.post("/api/opportunities", json=opp_payload, headers=stu_hdr).status_code == 403
        assert client.post("/api/opportunities", json=opp_payload, headers=adm_hdr).status_code == 201

        assert client.post("/api/opportunities/verify-url", json={"url": "https://careers.google.com/students/"}).status_code == 401
        assert client.post("/api/opportunities/verify-url", json={"url": "https://careers.google.com/students/"}, headers=bad_hdr).status_code == 401
        assert client.post("/api/opportunities/verify-url", json={"url": "https://careers.google.com/students/"}, headers=stu_hdr).status_code == 403

        # 7. SSRF protection on /api/opportunities/verify-url (requires admin token)
        for bad_url in ("http://127.0.0.1:8000/api/health", "http://169.254.169.254/latest/meta-data", "file:///C:/Windows/win.ini"):
            ssrf_res = client.post("/api/opportunities/verify-url", json={"url": bad_url}, headers=adm_hdr)
            assert ssrf_res.status_code == 200
            assert ssrf_res.json()["is_official"] is False
            assert ssrf_res.json()["reachable"] is False
            assert "Blocked:" in ssrf_res.json()["reason"]

        # 8. SSRF redirect bypass protection
        import httpx
        from app.engine import verifier as verifier_mod

        class RedirectingHttpxClient:
            def __init__(self, *args, **kwargs):
                pass

            def __enter__(self):
                return self

            def __exit__(self, *args):
                return False

            def get(self, url):
                class Resp:
                    status_code = 302
                    headers = {"location": "http://127.0.0.1:8000/internal"}
                    text = ""

                return Resp()

        monkeypatch.setattr(httpx, "Client", RedirectingHttpxClient)
        with db_mod.db_session() as conn:
            redir_res = verifier_mod.verify_url_live("https://careers.google.com/students/", conn)
            assert redir_res["is_official"] is False
            assert redir_res["reachable"] is False
            assert "Blocked redirect:" in redir_res["reason"]
    finally:
        email_service.reset_email_state_for_tests()
        db_mod.DB_PATH = orig_db_path
        if orig_force is None:
            os.environ.pop("SKILL_ORBIT_FORCE_SQLITE", None)
        else:
            os.environ["SKILL_ORBIT_FORCE_SQLITE"] = orig_force
        if os.path.exists(temp_db):
            os.remove(temp_db)


def test_phase18_notifications_exports_and_pending_opportunities():
    with tempfile.NamedTemporaryFile(suffix=".db", delete=False) as tf:
        temp_db = tf.name

    orig_db_path = db_mod.DB_PATH
    orig_force = os.environ.get("SKILL_ORBIT_FORCE_SQLITE")
    orig_strict = os.environ.get("SKILL_ORBIT_STRICT_ADMIN_AUTH")
    try:
        os.environ["SKILL_ORBIT_FORCE_SQLITE"] = "1"
        os.environ["SKILL_ORBIT_STRICT_ADMIN_AUTH"] = "true"
        db_mod.DB_PATH = temp_db
        db_mod.init_db()
        with db_mod.db_session() as conn:
            conn.execute(
                "INSERT INTO users (full_name, mobile, email, role, password_hash, created_at, updated_at) "
                "VALUES ('Stu18', '9999999911', 'stu18@test.local', 'student', ?, '2026-12-17', '2026-12-17')",
                (hash_password("Pass@123"),),
            )
            conn.execute(
                "INSERT INTO users (full_name, mobile, email, role, password_hash, created_at, updated_at) "
                "VALUES ('Adm18', '9999999912', 'adm18@test.local', 'admin', ?, '2026-12-17', '2026-12-17')",
                (hash_password("Pass@123"),),
            )
            conn.execute(
                "INSERT INTO opportunities (opportunity_id, title, organization, company_tier, category, "
                "short_description, detailed_description, official_registration_url, source_url, verification_date, "
                "status, verification_status, approval_status, content_hash, created_at, updated_at) VALUES "
                "('SKO-A1', 'Approved Course', 'Google', 'Tier 1', 'Company Courses', 's', 'd', "
                "'https://careers.google.com', 'https://careers.google.com', '2026-12-17', 'Open', 'Verified', 'Approved', 'h-a1', '2026-12-17', '2026-12-17'), "
                "('SKO-P1', 'Pending Intern', 'Google', 'Tier 1', 'Internships', 's', 'd', "
                "'https://careers.google.com', 'https://careers.google.com', '2026-12-17', 'Open', 'Verified', 'Pending', 'h-p1', '2026-12-17', '2026-12-17')"
            )
            conn.execute(
                "INSERT INTO notifications (audience, alert_type, title, message, is_read, created_at) "
                "VALUES ('student', 'info', 'Stu Alert', 'Msg', 0, '2026-12-17'), "
                "('admin', 'new_discovery', 'Adm Alert', 'Msg', 0, '2026-12-17')"
            )
            stu_id = conn.execute("SELECT id FROM users WHERE email = 'stu18@test.local'").fetchone()["id"]
            adm_id = conn.execute("SELECT id FROM users WHERE email = 'adm18@test.local'").fetchone()["id"]
            stu_hdr = {"Authorization": f"Bearer {create_session(conn, stu_id)}"}
            adm_hdr = {"Authorization": f"Bearer {create_session(conn, adm_id)}"}

        client = TestClient(app)

        # Notifications
        assert client.get("/api/notifications?audience=student").status_code == 200
        assert client.get("/api/notifications?audience=admin").status_code == 401
        assert client.get("/api/notifications?audience=admin", headers=stu_hdr).status_code == 403
        assert client.get("/api/notifications?audience=admin", headers=adm_hdr).status_code == 200
        assert client.post("/api/notifications/1/read").status_code == 401
        assert client.post("/api/notifications/1/read", headers=stu_hdr).status_code == 403
        assert client.post("/api/notifications/1/read", headers=adm_hdr).status_code == 200

        # Exports
        assert client.get("/api/export/json").status_code == 200
        assert client.get("/api/export/csv").status_code == 200
        assert client.get("/api/export/json?approval_status=Pending").status_code == 401
        assert client.get("/api/export/csv?approval_status=All").status_code == 401
        assert client.get("/api/export/json?approval_status=Pending", headers=stu_hdr).status_code == 403
        assert client.get("/api/export/json?approval_status=Pending", headers=adm_hdr).status_code == 200
        assert client.get("/api/export/csv?approval_status=All", headers=adm_hdr).status_code == 200
        assert client.get("/api/export/json?approval_status=Bogus").status_code == 400

        # Pending opportunities
        assert client.get("/api/opportunities").status_code == 200
        assert client.get("/api/opportunities?approval_status=Pending").status_code == 401
        assert client.get("/api/opportunities?approval_status=Pending", headers=stu_hdr).status_code == 403
        assert client.get("/api/opportunities?approval_status=Pending", headers=adm_hdr).status_code == 200
        assert client.get("/api/opportunities?approval_status=Bogus").status_code == 400
    finally:
        db_mod.DB_PATH = orig_db_path
        if orig_force is None:
            os.environ.pop("SKILL_ORBIT_FORCE_SQLITE", None)
        else:
            os.environ["SKILL_ORBIT_FORCE_SQLITE"] = orig_force
        if orig_strict is None:
            os.environ.pop("SKILL_ORBIT_STRICT_ADMIN_AUTH", None)
        else:
            os.environ["SKILL_ORBIT_STRICT_ADMIN_AUTH"] = orig_strict
        if os.path.exists(temp_db):
            os.remove(temp_db)

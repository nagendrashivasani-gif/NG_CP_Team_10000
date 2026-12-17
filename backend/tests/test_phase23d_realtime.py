import os
import tempfile
from apscheduler.schedulers.background import BackgroundScheduler
from fastapi.testclient import TestClient

import app.database as db_mod
from app.auth import create_session, hash_password
from app.engine.crawler import run_discovery_cycle
from app.main import app
from app.scheduler.jobs import configure_scheduler
from app.seed import seed_database


def _setup_db():
    fd, path = tempfile.mkstemp(suffix=".db")
    os.close(fd)
    orig_db = db_mod.DB_PATH
    orig_force = os.environ.get("SKILL_ORBIT_FORCE_SQLITE")
    os.environ["SKILL_ORBIT_FORCE_SQLITE"] = "1"
    db_mod.DB_PATH = path
    db_mod.init_db()
    conn = db_mod.get_connection()
    seed_database(conn)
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


def test_live_refresh_student_vs_admin_isolation():
    conn, path, orig_db, orig_force = _setup_db()
    prev_strict = os.environ.get("SKILL_ORBIT_STRICT_ADMIN_AUTH")
    os.environ["SKILL_ORBIT_STRICT_ADMIN_AUTH"] = "true"
    try:
        conn.execute(
            "INSERT INTO users (full_name, mobile, email, college_name, role, password_hash, created_at, updated_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            ("Stu23D", "9111111111", "stu23d@test.in", "NIT", "student", hash_password("Pass@123"), "2026-01-01", "2026-01-01"),
        )
        conn.execute(
            "INSERT INTO users (full_name, mobile, email, college_name, role, password_hash, created_at, updated_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            ("Adm23D", "9222222222", "adm23d@test.in", "HQ", "admin", hash_password("Pass@123"), "2026-01-01", "2026-01-01"),
        )
        conn.execute(
            "INSERT INTO opportunities (opportunity_id, title, organization, company_tier, category, short_description, detailed_description, official_registration_url, source_url, verification_date, status, verification_status, approval_status, content_hash, created_at, updated_at) "
            "VALUES ('SKO-23D1', 'Microsoft Live Refresh Course', 'Microsoft', 'Tier 1', 'Company Courses', 'Pending course', 'Pending course', 'https://learn.microsoft.com/23d1', 'https://learn.microsoft.com', '2026-12-17', 'Open', 'Verified', 'Pending', 'h-23d1', '2026-12-17', '2026-12-17')"
        )
        conn.execute(
            "INSERT INTO notifications (audience, alert_type, title, message, is_read, created_at) VALUES ('admin', 'sync_failure', 'Admin Only Alert', 'Private admin alert', 0, '2026-12-17')"
        )
        conn.commit()

        stu_id = conn.execute("SELECT id FROM users WHERE email = 'stu23d@test.in'").fetchone()["id"]
        adm_id = conn.execute("SELECT id FROM users WHERE email = 'adm23d@test.in'").fetchone()["id"]
        stu_tok = create_session(conn, stu_id)
        adm_tok = create_session(conn, adm_id)

        client = TestClient(app)

        # Student sees only Approved opportunities; Pending is excluded and /api/opportunities?approval_status=Pending is 403
        stu_opps = client.get("/api/opportunities?approval_status=Approved").json()
        assert all(o["opportunity_id"] != "SKO-23D1" for o in stu_opps)
        assert client.get("/api/opportunities?approval_status=Pending", headers={"Authorization": f"Bearer {stu_tok}"}).status_code == 403

        # Student cannot access admin notifications
        assert client.get("/api/notifications?audience=admin", headers={"Authorization": f"Bearer {stu_tok}"}).status_code == 403

        # Admin sees Pending item via Bearer auth
        adm_pending = client.get("/api/opportunities?approval_status=Pending", headers={"Authorization": f"Bearer {adm_tok}"})
        assert adm_pending.status_code == 200
        assert any(o["opportunity_id"] == "SKO-23D1" for o in adm_pending.json())

        # Admin approves -> immediately visible on next student refresh
        app_res = client.post(
            "/api/opportunities/SKO-23D1/approve",
            headers={"Authorization": f"Bearer {adm_tok}"},
            json={"admin_notes": "Approved for 23D"},
        )
        assert app_res.status_code == 200
        stu_opps_after = client.get("/api/opportunities?approval_status=Approved").json()
        assert any(o["opportunity_id"] == "SKO-23D1" for o in stu_opps_after)
    finally:
        if prev_strict is None:
            os.environ.pop("SKILL_ORBIT_STRICT_ADMIN_AUTH", None)
        else:
            os.environ["SKILL_ORBIT_STRICT_ADMIN_AUTH"] = prev_strict
        _teardown_db(conn, path, orig_db, orig_force)


def test_expired_opportunity_marked_closed_and_scheduler_no_duplicates():
    conn, path, orig_db, orig_force = _setup_db()
    try:
        conn.execute(
            "INSERT INTO opportunities (opportunity_id, title, organization, company_tier, category, short_description, detailed_description, official_registration_url, source_url, application_deadline, verification_date, status, verification_status, approval_status, content_hash, created_at, updated_at) "
            "VALUES ('SKO-EXP1', 'Expired Event 2020', 'Microsoft', 'Tier 1', 'Events', 'Old event', 'Old event', 'https://learn.microsoft.com/exp1', 'https://learn.microsoft.com', '2020-01-01', '2020-01-01', 'Open', 'Verified', 'Approved', 'h-exp1', '2020-01-01', '2020-01-01')"
        )
        conn.commit()
        run_discovery_cycle(conn, crawl_live=False, use_search_engine=False, use_feeds_and_apis=False)
        row = conn.execute("SELECT status FROM opportunities WHERE opportunity_id = 'SKO-EXP1'").fetchone()
        assert row["status"] == "Closed"

        scheduler = BackgroundScheduler()
        scheduler.start(paused=True)
        try:
            configure_scheduler(scheduler)
            configure_scheduler(scheduler)
            jobs = scheduler.get_jobs()
            assert len(jobs) == 2
            assert all(j.max_instances == 1 and j.coalesce is True for j in jobs)
        finally:
            scheduler.shutdown(wait=False)
    finally:
        _teardown_db(conn, path, orig_db, orig_force)

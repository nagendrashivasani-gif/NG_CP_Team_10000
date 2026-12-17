import os
import tempfile
from fastapi.testclient import TestClient

import app.database as db_mod
from app.auth import create_session, hash_password
from app.integrations.rss_clients import (
    AUTHORIZED_RSS_SOURCES,
    UNSUPPORTED_RSS_SOURCES,
    OfficialRssClient,
)
from app.main import app
from app.seed import seed_database
from app.services import email_service
from app.services.opportunity_sync import dry_run_authorized_sources, sync_authorized_sources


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


def test_expanded_official_rss_sources_and_unsupported_list():
    names = {s["name"] for s in AUTHORIZED_RSS_SOURCES}
    assert "Google Research Blog" in names
    assert "AWS Developer Blog" in names
    assert len(AUTHORIZED_RSS_SOURCES) == 10
    assert len(UNSUPPORTED_RSS_SOURCES) >= 3


def test_rss_health_metrics_and_zero_result_differentiation(monkeypatch):
    rss_xml_with_opp = """<?xml version="1.0"?>
    <rss version="2.0"><channel>
      <item><title>AWS Cloud Training Workshop 2027</title>
      <link>https://aws.amazon.com/blogs/developer/workshop-2027/</link>
      <description>Free official training workshop registration open.</description></item>
    </channel></rss>"""
    rss_xml_zero_opps = """<?xml version="1.0"?>
    <rss version="2.0"><channel>
      <item><title>Quarterly Infrastructure Changelog</title>
      <link>https://research.google/blog/changelog/</link>
      <description>Routine maintenance note.</description></item>
    </channel></rss>"""

    monkeypatch.setattr(
        "app.integrations.rss_clients.AUTHORIZED_RSS_SOURCES",
        [
            {"name": "AWS Dev", "organization": "Amazon AWS", "tier": "Tier 1", "url": "https://aws.amazon.com/blogs/developer/feed/", "default_category": "Company Courses"},
            {"name": "Google Research", "organization": "Google", "tier": "Tier 1", "url": "https://research.google/blog/rss/", "default_category": "Events"},
            {"name": "Broken Feed", "organization": "Broken", "tier": "Tier 1", "url": "https://broken.invalid/rss", "default_category": "Events"},
        ],
    )
    client = OfficialRssClient()

    def fake_fetch(url):
        if "broken.invalid" in url:
            raise RuntimeError("Timeout")
        if "research.google" in url:
            return rss_xml_zero_opps
        return rss_xml_with_opp

    monkeypatch.setattr(client, "fetch_text", fake_fetch)
    items, health = client.fetch_all_with_health(limit_per_feed=2)
    assert len(items) == 1
    assert health[0]["status"] == "OK" and health[0]["zero_results"] is False
    assert health[1]["status"] == "OK" and health[1]["zero_results"] is True
    assert health[2]["status"] == "Failed" and health[2]["http_status"] is None
    assert all("response_time_ms" in h for h in health)


def test_sync_monitoring_and_admin_sources_health_endpoint(monkeypatch):
    email_service.reset_email_state_for_tests()
    conn, path, orig_db, orig_force = _setup_db()
    prev_strict = os.environ.get("SKILL_ORBIT_STRICT_ADMIN_AUTH")
    os.environ["SKILL_ORBIT_STRICT_ADMIN_AUTH"] = "true"
    monkeypatch.setenv("ADMIN_ALERT_EMAIL", "admin@test.local")
    try:
        conn.execute(
            "INSERT INTO users (full_name, mobile, email, role, password_hash, created_at, updated_at) VALUES "
            "('Stu23F', '9555555551', 'stu23f@test.in', 'student', ?, '2026-12-17', '2026-12-17'), "
            "('Adm23F', '9555555552', 'adm23f@test.in', 'admin', ?, '2026-12-17', '2026-12-17')",
            (hash_password("Pass@123"), hash_password("Pass@123")),
        )
        conn.commit()
        stu_id = conn.execute("SELECT id FROM users WHERE email = 'stu23f@test.in'").fetchone()["id"]
        adm_id = conn.execute("SELECT id FROM users WHERE email = 'adm23f@test.in'").fetchone()["id"]
        stu_tok = create_session(conn, stu_id)
        adm_tok = create_session(conn, adm_id)

        sample_health = [
            {"source": "S1", "status": "OK", "fetched": 1, "error": None},
            {"source": "S2", "status": "OK", "fetched": 0, "error": None},
            {"source": "S3", "status": "Failed", "fetched": 0, "error": "503"},
        ]
        sample_items = [
            {
                "title": "Salesforce Official Trailhead Bootcamp 2027",
                "organization": "Salesforce",
                "company_tier": "Tier 1",
                "category": "Company Courses",
                "short_description": "Official Salesforce developer bootcamp and certification prep.",
                "detailed_description": "Official Salesforce developer bootcamp and certification prep.",
                "official_registration_url": "https://developer.salesforce.com/bootcamp-2027",
                "source_url": "https://developer.salesforce.com/blogs/feed",
                "application_deadline": "2027-12-31",
            }
        ]
        monkeypatch.setattr(
            "app.services.opportunity_sync._collect_from_all_authorized_clients",
            lambda: (sample_items, sample_health),
        )

        dry = dry_run_authorized_sources(conn)
        assert dry["working_with_new_count"] == 1
        assert dry["working_zero_results_count"] == 1
        assert len(dry["failed_sources"]) == 1
        assert len(dry["unsupported_sources"]) >= 2

        sync_res = sync_authorized_sources(conn, auto_approve=False)
        assert sync_res["newly_added"] == 1
        assert sync_res["approval_status"] == "Pending"

        client = TestClient(app)
        assert client.get("/api/admin/sources/health").status_code == 401
        assert client.get("/api/admin/sources/health", headers={"Authorization": f"Bearer {stu_tok}"}).status_code == 403
        res = client.get("/api/admin/sources/health", headers={"Authorization": f"Bearer {adm_tok}"})
        assert res.status_code == 200
        data = res.json()
        assert data["authorized_rss_feeds"] == 10
        assert data["active_registry_sources"] >= 39
    finally:
        email_service.reset_email_state_for_tests()
        if prev_strict is None:
            os.environ.pop("SKILL_ORBIT_STRICT_ADMIN_AUTH", None)
        else:
            os.environ["SKILL_ORBIT_STRICT_ADMIN_AUTH"] = prev_strict
        _teardown_db(conn, path, orig_db, orig_force)

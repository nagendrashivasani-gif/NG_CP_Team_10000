import os
import sqlite3
import tempfile
from fastapi.testclient import TestClient

import app.database as db_mod
from app.auth import create_session, hash_password
from app.engine import feeds_and_apis, search_discovery
from app.main import app
from app.seed import seed_database


def test_expired_opportunities_auto_hidden_from_website():
    with tempfile.NamedTemporaryFile(suffix=".db", delete=False) as tf:
        temp_db = tf.name

    orig_db_path = db_mod.DB_PATH
    orig_force = os.environ.get("SKILL_ORBIT_FORCE_SQLITE")
    try:
        os.environ["SKILL_ORBIT_FORCE_SQLITE"] = "1"
        db_mod.DB_PATH = temp_db
        db_mod.init_db()
        with db_mod.db_session() as conn:
            seed_database(conn)
        conn = sqlite3.connect(temp_db)
        try:
            conn.execute(
                """
                INSERT INTO opportunities (
                    opportunity_id, title, organization, company_tier, category,
                    short_description, detailed_description, application_deadline,
                    official_registration_url, source_url, verification_date,
                    status, verification_status, approval_status, content_hash, created_at, updated_at
                ) VALUES
                ('ACT-1', 'Active Internship', 'Google', 'Tier 1', 'Internship', 's', 'd', '2099-12-31',
                 'https://careers.google.com', 'https://careers.google.com', '2026-12-16', 'Open', 'Verified', 'Approved', 'h-act', '2026-12-16', '2026-12-16'),
                ('EXP-1', 'Expired Hackathon', 'TCS', 'Tier 1', 'Hackathon', 's', 'd', '2020-01-01',
                 'https://codevita.tcsapps.com', 'https://codevita.tcsapps.com', '2026-12-16', 'Open', 'Verified', 'Approved', 'h-exp', '2026-12-16', '2026-12-16')
                """
            )
            conn.commit()
        finally:
            conn.close()

        client = TestClient(app)
        res = client.get("/api/opportunities")
        assert res.status_code == 200
        ids = [o["opportunity_id"] for o in res.json()]
        assert "ACT-1" in ids
        assert "EXP-1" not in ids

        res_all = client.get("/api/opportunities?include_closed=true")
        assert res_all.status_code == 200
        ids_all = [o["opportunity_id"] for o in res_all.json()]
        assert "ACT-1" in ids_all and "EXP-1" in ids_all
    finally:
        db_mod.DB_PATH = orig_db_path
        if orig_force is None:
            os.environ.pop("SKILL_ORBIT_FORCE_SQLITE", None)
        else:
            os.environ["SKILL_ORBIT_FORCE_SQLITE"] = orig_force
        if os.path.exists(temp_db):
            os.remove(temp_db)


def test_official_feeds_sync_deduplicates_and_updates_company_spotlight(monkeypatch):
    monkeypatch.setattr(
        feeds_and_apis,
        "fetch_microsoft_learn_courses",
        lambda limit=3: [
            {
                "title": "Azure AI Fundamentals Live Course",
                "organization": "Microsoft",
                "company_tier": "Tier 1",
                "category": "Skill Development",
                "subcategory": "Official Cloud & Tech Course",
                "short_description": "Official MS Learn course",
                "detailed_description": "Official MS Learn course details",
                "duration": "4 hours",
                "cost_type": "Free",
                "registration_fee": "Free",
                "official_registration_url": "https://learn.microsoft.com/en-us/training/courses/ai-900t00",
                "source_url": "https://learn.microsoft.com/en-us/training/",
                "skills": ["Beginner", "Azure"],
            }
        ],
    )
    monkeypatch.setattr(
        feeds_and_apis,
        "fetch_official_rss_opportunities",
        lambda limit_per_feed=2: [
            {
                "title": "Azure AI Fundamentals Live Course",
                "organization": "Microsoft",
                "company_tier": "Tier 1",
                "category": "Skill Development",
                "subcategory": "Duplicate Test",
                "short_description": "Duplicate should be skipped",
                "detailed_description": "Duplicate should be skipped",
                "duration": "4 hours",
                "cost_type": "Free",
                "registration_fee": "Free",
                "official_registration_url": "https://learn.microsoft.com/en-us/training/courses/ai-900t00",
                "source_url": "https://learn.microsoft.com/en-us/training/",
                "skills": ["Azure"],
            }
        ],
    )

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
                "VALUES ('Adm', '9999999902', 'adm_fd@test.local', 'admin', ?, '2026-12-17', '2026-12-17')",
                (hash_password("Pass@123"),),
            )
            adm_id = conn.execute("SELECT id FROM users WHERE email = 'adm_fd@test.local'").fetchone()["id"]
            adm_hdr = {"Authorization": f"Bearer {create_session(conn, adm_id)}"}

        client = TestClient(app)
        res = client.post("/api/engine/sync-official-feeds?auto_approve=true", headers=adm_hdr)
        assert res.status_code == 200
        data = res.json()
        assert data["newly_added"] == 1
        assert data["duplicates_skipped"] == 1

        comps = client.get("/api/companies").json()
        ms = [c for c in comps if c["organization"] == "Microsoft"][0]
        assert ms["latest_update_title"] == "Azure AI Fundamentals Live Course"
        assert ms["opportunity_count"] == 1
    finally:
        db_mod.DB_PATH = orig_db_path
        if orig_force is None:
            os.environ.pop("SKILL_ORBIT_FORCE_SQLITE", None)
        else:
            os.environ["SKILL_ORBIT_FORCE_SQLITE"] = orig_force
        if os.path.exists(temp_db):
            os.remove(temp_db)


def test_search_discovery_filters_third_party_and_queues_official(monkeypatch):
    def fake_fetch(query: str, scope: str = "all", timeout: float = 10.0):
        return [
            {
                "title": "Smart India Hackathon 2026",
                "url": "https://www.sih.gov.in/sih2026PS",
                "snippet": "Official Smart India Hackathon deadline 2099-10-15.",
            },
            {
                "title": "Fake Telegram Channel Internship",
                "url": "https://t.me/fake_internships",
                "snippet": "Unofficial channel",
            },
            {
                "title": "AICTE National Internship Portal",
                "url": "https://internship.aicte-india.org/",
                "snippet": "Government internships for students.",
            },
        ]

    monkeypatch.setattr(search_discovery, "fetch_search_results", fake_fetch)

    with tempfile.NamedTemporaryFile(suffix=".db", delete=False) as tf:
        temp_db = tf.name

    orig_db_path = db_mod.DB_PATH
    orig_force = os.environ.get("SKILL_ORBIT_FORCE_SQLITE")
    try:
        os.environ["SKILL_ORBIT_FORCE_SQLITE"] = "1"
        db_mod.DB_PATH = temp_db
        db_mod.init_db()
        with db_mod.db_session() as conn:
            seed_database(conn)
            conn.execute(
                "INSERT INTO users (full_name, mobile, email, role, password_hash, created_at, updated_at) "
                "VALUES ('Adm', '9999999901', 'adm_sd@test.local', 'admin', ?, '2026-12-17', '2026-12-17')",
                (hash_password("Pass@123"),),
            )
            adm_id = conn.execute("SELECT id FROM users WHERE email = 'adm_sd@test.local'").fetchone()["id"]
            adm_hdr = {"Authorization": f"Bearer {create_session(conn, adm_id)}"}

        client = TestClient(app)
        prev = client.get("/api/engine/search-preview?query=hackathon", headers=adm_hdr)
        assert prev.status_code == 200
        pdata = prev.json()
        assert pdata["count"] == 2
        urls = [i["official_registration_url"] for i in pdata["items"]]
        assert "https://t.me/fake_internships" not in urls
        assert "https://www.sih.gov.in/sih2026PS" in urls

        ing = client.post("/api/engine/search-discover?query=hackathon", headers=adm_hdr)
        assert ing.status_code == 200
        idata = ing.json()
        assert idata["newly_queued"] == 2
        assert idata["duplicates_skipped"] == 0

        # Second run should deduplicate
        ing2 = client.post("/api/engine/search-discover?query=hackathon", headers=adm_hdr)
        assert ing2.status_code == 200
        assert ing2.json()["newly_queued"] == 0
        assert ing2.json()["duplicates_skipped"] == 2
    finally:
        db_mod.DB_PATH = orig_db_path
        if orig_force is None:
            os.environ.pop("SKILL_ORBIT_FORCE_SQLITE", None)
        else:
            os.environ["SKILL_ORBIT_FORCE_SQLITE"] = orig_force
        if os.path.exists(temp_db):
            os.remove(temp_db)


def test_official_feeds_sync_deduplicates_and_updates_company_spotlight(monkeypatch):
    monkeypatch.setattr(
        feeds_and_apis,
        "fetch_microsoft_learn_courses",
        lambda limit=3: [
            {
                "title": "Azure AI Fundamentals Live Course",
                "organization": "Microsoft",
                "company_tier": "Tier 1",
                "category": "Skill Development",
                "subcategory": "Official Cloud & Tech Course",
                "short_description": "Official MS Learn course",
                "detailed_description": "Official MS Learn course details",
                "duration": "4 hours",
                "cost_type": "Free",
                "registration_fee": "Free",
                "official_registration_url": "https://learn.microsoft.com/en-us/training/courses/ai-900t00",
                "source_url": "https://learn.microsoft.com/en-us/training/",
                "skills": ["Beginner", "Azure"],
            }
        ],
    )
    monkeypatch.setattr(
        feeds_and_apis,
        "fetch_official_rss_opportunities",
        lambda limit_per_feed=2: [
            {
                "title": "Azure AI Fundamentals Live Course",
                "organization": "Microsoft",
                "company_tier": "Tier 1",
                "category": "Skill Development",
                "subcategory": "Duplicate Test",
                "short_description": "Duplicate should be skipped",
                "detailed_description": "Duplicate should be skipped",
                "duration": "4 hours",
                "cost_type": "Free",
                "registration_fee": "Free",
                "official_registration_url": "https://learn.microsoft.com/en-us/training/courses/ai-900t00",
                "source_url": "https://learn.microsoft.com/en-us/training/",
                "skills": ["Azure"],
            }
        ],
    )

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
                "VALUES ('Adm', '9999999902', 'adm_fd@test.local', 'admin', ?, '2026-12-17', '2026-12-17')",
                (hash_password("Pass@123"),),
            )
            adm_id = conn.execute("SELECT id FROM users WHERE email = 'adm_fd@test.local'").fetchone()["id"]
            adm_hdr = {"Authorization": f"Bearer {create_session(conn, adm_id)}"}

        client = TestClient(app)
        res = client.post("/api/engine/sync-official-feeds?auto_approve=true", headers=adm_hdr)
        assert res.status_code == 200
        data = res.json()
        assert data["newly_added"] == 1
        assert data["duplicates_skipped"] == 1

        comps = client.get("/api/companies").json()
        ms = [c for c in comps if c["organization"] == "Microsoft"][0]
        assert ms["latest_update_title"] == "Azure AI Fundamentals Live Course"
        assert ms["opportunity_count"] == 1
    finally:
        db_mod.DB_PATH = orig_db_path
        if orig_force is None:
            os.environ.pop("SKILL_ORBIT_FORCE_SQLITE", None)
        else:
            os.environ["SKILL_ORBIT_FORCE_SQLITE"] = orig_force
        if os.path.exists(temp_db):
            os.remove(temp_db)

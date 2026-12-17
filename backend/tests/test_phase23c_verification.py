import os
import tempfile
from fastapi.testclient import TestClient

import app.database as db_mod
from app.auth import create_session, hash_password
from app.main import app
from app.seed import seed_database
from app.services.opportunity_sync import dry_run_authorized_sources, sync_authorized_sources
from app.services.verification_engine import (
    CLASSIFICATION_DUPLICATE,
    CLASSIFICATION_EXPIRED,
    CLASSIFICATION_NEEDS_REVIEW,
    CLASSIFICATION_REJECTED,
    CLASSIFICATION_VERIFIED_HIGH,
    can_modify_existing_opportunity,
    evaluate_opportunity_candidate,
    is_auto_approval_enabled,
)


def _setup_temp_db():
    fd, path = tempfile.mkstemp(suffix=".db")
    os.close(fd)
    orig_db_path = db_mod.DB_PATH
    orig_force = os.environ.get("SKILL_ORBIT_FORCE_SQLITE")
    os.environ["SKILL_ORBIT_FORCE_SQLITE"] = "1"
    db_mod.DB_PATH = path
    db_mod.init_db()
    conn = db_mod.get_connection()
    seed_database(conn)
    return conn, path, orig_db_path, orig_force


def _teardown_temp_db(conn, path, orig_db_path, orig_force):
    conn.close()
    db_mod.DB_PATH = orig_db_path
    if orig_force is None:
        os.environ.pop("SKILL_ORBIT_FORCE_SQLITE", None)
    else:
        os.environ["SKILL_ORBIT_FORCE_SQLITE"] = orig_force
    if os.path.exists(path):
        os.remove(path)


def test_official_trusted_source_high_confidence_dry_run():
    conn, path, orig_db, orig_force = _setup_temp_db()
    try:
        assert is_auto_approval_enabled() is False
        cand = {
            "title": "Microsoft Azure AI Fundamentals Official Course",
            "organization": "Microsoft",
            "category": "Company Courses",
            "official_registration_url": "https://learn.microsoft.com/en-us/training/paths/azure-ai/",
            "source_url": "https://learn.microsoft.com/en-us/training/",
            "short_description": "Official self-paced Microsoft Learn course covering Azure AI fundamentals and certification prep.",
            "application_deadline": "2027-12-31",
        }
        res = evaluate_opportunity_candidate(cand, conn, dry_run=True)
        assert res["classification"] == CLASSIFICATION_VERIFIED_HIGH
        assert res["verification_score"] >= 90
        assert res["auto_approval_eligible"] is True
        assert res["auto_approval_enabled"] is False
        assert "Dry-Run" in res["recommendation"]
        assert res["failed_checks"] == []
    finally:
        _teardown_temp_db(conn, path, orig_db, orig_force)


def test_untrusted_source_and_spoofed_org_rejected():
    conn, path, orig_db, orig_force = _setup_temp_db()
    try:
        untrusted = {
            "title": "Free Python Course",
            "organization": "RandomBlog",
            "category": "Company Courses",
            "official_registration_url": "https://random-untrusted-site.example.org/course",
            "short_description": "An unverified course from an unknown website with no registry entry.",
            "application_deadline": "2027-10-01",
        }
        res1 = evaluate_opportunity_candidate(untrusted, conn, dry_run=True)
        assert res1["classification"] == CLASSIFICATION_REJECTED
        assert res1["auto_approval_eligible"] is False
        assert "untrusted_or_unregistered_source" in res1["failed_checks"]

        spoofed = {
            "title": "Google Cloud Official Internship",
            "organization": "Google",
            "category": "Internships",
            "official_registration_url": "https://learn.microsoft.com/en-us/spoof-test",
            "short_description": "Claiming Google while pointing to another organization's domain.",
            "application_deadline": "2027-10-01",
        }
        res2 = evaluate_opportunity_candidate(spoofed, conn, dry_run=True)
        assert res2["classification"] == CLASSIFICATION_REJECTED
        assert "organization_url_mismatch" in res2["failed_checks"]
        assert res2["auto_approval_eligible"] is False
    finally:
        _teardown_temp_db(conn, path, orig_db, orig_force)


def test_unsafe_url_missing_url_and_invalid_category_rejected():
    conn, path, orig_db, orig_force = _setup_temp_db()
    try:
        unsafe = evaluate_opportunity_candidate(
            {
                "title": "Internal Metadata Test",
                "organization": "Microsoft",
                "category": "Events",
                "official_registration_url": "http://169.254.169.254/latest/meta-data/",
                "short_description": "Unsafe SSRF target URL test.",
            },
            conn,
        )
        assert unsafe["classification"] == CLASSIFICATION_REJECTED
        assert unsafe["auto_approval_eligible"] is False

        missing_url = evaluate_opportunity_candidate(
            {
                "title": "Missing URL Course",
                "organization": "Microsoft",
                "category": "Company Courses",
                "official_registration_url": "",
                "short_description": "No registration URL provided.",
            },
            conn,
        )
        assert missing_url["classification"] == CLASSIFICATION_REJECTED
        assert "missing_registration_url" in missing_url["failed_checks"]

        # Mandatory failure despite otherwise high-quality official Microsoft data
        bad_cat = evaluate_opportunity_candidate(
            {
                "title": "Microsoft Full-Time Career Role",
                "organization": "Microsoft",
                "category": "Career",
                "official_registration_url": "https://learn.microsoft.com/en-us/training/career-role",
                "short_description": "Disallowed category 'Career' must fail mandatory check.",
                "application_deadline": "2027-12-31",
            },
            conn,
        )
        assert bad_cat["classification"] == CLASSIFICATION_REJECTED
        assert bad_cat["auto_approval_eligible"] is False
        assert any(f.startswith("disallowed_category") for f in bad_cat["failed_checks"])
    finally:
        _teardown_temp_db(conn, path, orig_db, orig_force)


def test_expired_duplicate_and_low_confidence_classification():
    conn, path, orig_db, orig_force = _setup_temp_db()
    try:
        expired = evaluate_opportunity_candidate(
            {
                "title": "Microsoft Expired Summit 2024",
                "organization": "Microsoft",
                "category": "Events",
                "official_registration_url": "https://learn.microsoft.com/en-us/events/2024-summit",
                "short_description": "This event deadline has already passed.",
                "application_deadline": "2024-01-15",
            },
            conn,
        )
        assert expired["classification"] == CLASSIFICATION_EXPIRED
        assert expired["auto_approval_eligible"] is False

        # Incomplete official opportunity -> NEEDS_ADMIN_REVIEW (missing deadline)
        incomplete = evaluate_opportunity_candidate(
            {
                "title": "Microsoft Developer Workshop",
                "organization": "Microsoft",
                "category": "Events",
                "official_registration_url": "https://learn.microsoft.com/en-us/events/dev-workshop",
                "short_description": "Official Microsoft workshop without a specified closing date.",
                "application_deadline": "Not Specified",
            },
            conn,
        )
        assert incomplete["classification"] == CLASSIFICATION_NEEDS_REVIEW
        assert incomplete["auto_approval_eligible"] is False
        assert "Application deadline not specified" in incomplete["warnings"]

        # Duplicate against seeded opportunity
        existing = conn.execute(
            "SELECT title, organization, official_registration_url FROM opportunities LIMIT 1"
        ).fetchone()
        dup = evaluate_opportunity_candidate(
            {
                "title": existing["title"],
                "organization": existing["organization"],
                "category": "Internships",
                "official_registration_url": existing["official_registration_url"],
                "short_description": "Duplicate of existing seeded record.",
                "application_deadline": "2027-12-31",
            },
            conn,
        )
        assert dup["classification"] == CLASSIFICATION_DUPLICATE
        assert dup["auto_approval_eligible"] is False
    finally:
        _teardown_temp_db(conn, path, orig_db, orig_force)


def test_approved_record_protection_and_auto_approval_disabled_by_default(monkeypatch):
    conn, path, orig_db, orig_force = _setup_temp_db()
    try:
        assert can_modify_existing_opportunity({"approval_status": "Approved"}) is False
        assert can_modify_existing_opportunity({"approval_status": "Pending"}) is True

        sample_items = [
            {
                "title": "Microsoft Official Cloud Bootcamp 2027",
                "organization": "Microsoft",
                "company_tier": "Tier 1",
                "category": "Company Courses",
                "short_description": "Official Microsoft Learn cloud bootcamp with hands-on labs.",
                "detailed_description": "Official Microsoft Learn cloud bootcamp with hands-on labs and certification.",
                "official_registration_url": "https://learn.microsoft.com/en-us/training/cloud-bootcamp-2027",
                "source_url": "https://learn.microsoft.com/en-us/training/",
                "application_deadline": "2027-11-30",
            },
            {
                "title": "Untrusted Telegram Internship",
                "organization": "Random",
                "company_tier": "Tier 2",
                "category": "Internships",
                "short_description": "Should be rejected by verification engine.",
                "detailed_description": "Should be rejected.",
                "official_registration_url": "https://t.me/fake_internship",
                "source_url": "https://t.me/fake_internship",
            },
        ]
        monkeypatch.setattr(
            "app.services.opportunity_sync._collect_from_all_authorized_clients",
            lambda: (sample_items, [{"source": "Microsoft Learn", "status": "OK", "fetched": 2, "error": None}]),
        )

        # Dry run makes zero DB writes
        before_cnt = conn.execute("SELECT COUNT(*) AS c FROM opportunities").fetchone()["c"]
        dry = dry_run_authorized_sources(conn)
        after_cnt = conn.execute("SELECT COUNT(*) AS c FROM opportunities").fetchone()["c"]
        assert before_cnt == after_cnt
        assert dry["dry_run"] is True
        assert dry["rejected_untrusted"] == 1
        assert dry["auto_approval_enabled"] is False

        # Even if auto_approve=True is passed, global disabled flag keeps new item Pending
        sync_res = sync_authorized_sources(conn, auto_approve=True)
        assert sync_res["newly_added"] == 1
        assert sync_res["items"][0]["approval_status"] == "Pending"
    finally:
        _teardown_temp_db(conn, path, orig_db, orig_force)


def test_admin_dry_run_endpoint_requires_admin_auth(monkeypatch):
    conn, path, orig_db, orig_force = _setup_temp_db()
    prev_strict = os.environ.get("SKILL_ORBIT_STRICT_ADMIN_AUTH")
    os.environ["SKILL_ORBIT_STRICT_ADMIN_AUTH"] = "true"
    try:
        conn.execute(
            "INSERT INTO users (full_name, mobile, email, college_name, role, password_hash, created_at, updated_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            ("Student", "9000000001", "stu23c@test.in", "NIT", "student", hash_password("Pass@123"), "2026-01-01", "2026-01-01"),
        )
        conn.execute(
            "INSERT INTO users (full_name, mobile, email, college_name, role, password_hash, created_at, updated_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            ("Admin", "9000000002", "adm23c@test.in", "HQ", "admin", hash_password("Pass@123"), "2026-01-01", "2026-01-01"),
        )
        conn.commit()
        stu_id = conn.execute("SELECT id FROM users WHERE email = 'stu23c@test.in'").fetchone()["id"]
        adm_id = conn.execute("SELECT id FROM users WHERE email = 'adm23c@test.in'").fetchone()["id"]
        stu_tok = create_session(conn, stu_id)
        adm_tok = create_session(conn, adm_id)

        monkeypatch.setattr(
            "app.services.opportunity_sync._collect_from_all_authorized_clients",
            lambda: ([], [{"source": "Mocked", "status": "OK", "fetched": 0, "error": None}]),
        )

        client = TestClient(app)
        assert client.get("/api/admin/verification/dry-run").status_code == 401
        assert client.get("/api/admin/verification/dry-run", headers={"Authorization": f"Bearer {stu_tok}"}).status_code == 403
        ok = client.get("/api/admin/verification/dry-run", headers={"Authorization": f"Bearer {adm_tok}"})
        assert ok.status_code == 200
        assert ok.json()["dry_run"] is True
        assert ok.json()["auto_approval_enabled"] is False
    finally:
        if prev_strict is None:
            os.environ.pop("SKILL_ORBIT_STRICT_ADMIN_AUTH", None)
        else:
            os.environ["SKILL_ORBIT_STRICT_ADMIN_AUTH"] = prev_strict
        _teardown_temp_db(conn, path, orig_db, orig_force)

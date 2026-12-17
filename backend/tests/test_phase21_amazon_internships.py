import os
import tempfile

import app.database as db_mod
from app.integrations.amazon_client import AmazonJobsClient, is_internship_title
from app.integrations.devpost_client import DevpostClient
from app.integrations.microsoft_client import MicrosoftLearnClient
from app.integrations.rss_clients import OfficialRssClient
from app.services.opportunity_sync import sync_authorized_sources


def test_amazon_internship_title_filter():
    assert is_internship_title("SDE I Intern, Amazon University Talent Acquisition") is True
    assert is_internship_title("Financial Analyst Intern") is True
    assert is_internship_title("Software Engineering Internship") is True
    assert is_internship_title("Area Manager , Program Manager - P2P") is False
    assert is_internship_title("Senior Software Development Engineer") is False
    assert is_internship_title("Internal Audit Specialist") is False


def test_amazon_client_pagination_and_non_internship_rejection(monkeypatch):
    client = AmazonJobsClient()
    pages = {
        "offset=0": {
            "hits": 3,
            "jobs": [
                {
                    "title": "SDE I Intern",
                    "job_path": "/en/jobs/1001/sde-i-intern",
                    "normalized_location": "Bengaluru, IND",
                    "job_category": "Software Development",
                    "description_short": "Build distributed systems.",
                },
                {
                    "title": "Area Manager , Program Manager - P2P",
                    "job_path": "/en/jobs/1002/area-manager",
                    "normalized_location": "Bengaluru, IND",
                    "job_category": "Operations",
                    "description_short": "Full-time manager role.",
                },
            ],
        },
        "offset=2": {
            "hits": 3,
            "jobs": [
                {
                    "title": "Data Center Security Intern",
                    "job_path": "/en/jobs/1003/dc-security-intern",
                    "normalized_location": "Mumbai, IND",
                    "job_category": "Security",
                    "description_short": "Security intern.",
                },
                {
                    "title": "SDE I Intern",
                    "job_path": "/en/jobs/1001/sde-i-intern",
                    "normalized_location": "Bengaluru, IND",
                },
            ],
        },
    }

    def fake_fetch_json(url):
        if "offset=0" in url:
            return pages["offset=0"]
        return pages["offset=2"]

    monkeypatch.setattr(client, "fetch_json", fake_fetch_json)
    items, health = client.fetch_internships(country="IND", limit=10, page_size=2, max_pages=2)
    assert health["status"] == "OK"
    assert health["rejected_non_internships"] == 1
    assert len(items) == 2
    assert all(i["category"] == "Internships" for i in items)
    assert items[0]["official_registration_url"] == "https://www.amazon.jobs/en/jobs/1001/sde-i-intern"
    assert items[1]["official_registration_url"] == "https://www.amazon.jobs/en/jobs/1003/dc-security-intern"


def test_amazon_client_failure_isolation_and_preserves_approved(monkeypatch):
    monkeypatch.setattr(MicrosoftLearnClient, "fetch_courses", lambda self, limit=3: [])
    monkeypatch.setattr(
        OfficialRssClient,
        "fetch_all_with_health",
        lambda self, limit_per_feed=2: ([], []),
    )
    monkeypatch.setattr(
        DevpostClient,
        "fetch_hackathons",
        lambda self, limit=4: (
            [
                {
                    "title": "Open AI Hackathon",
                    "organization": "Devpost",
                    "company_tier": "Tier 2",
                    "category": "Hackathons",
                    "subcategory": "Official Hackathon",
                    "short_description": "Hackathon",
                    "detailed_description": "Hackathon",
                    "official_registration_url": "https://open-ai.devpost.com/",
                    "source_url": "https://devpost.com/hackathons",
                    "skills": ["AI"],
                }
            ],
            {"source": "Devpost", "organization": "Devpost", "integration_type": "API", "status": "OK", "fetched": 1, "error": None},
        ),
    )

    def broken_amazon(self, *args, **kwargs):
        raise RuntimeError("Simulated Amazon API timeout")

    monkeypatch.setattr(AmazonJobsClient, "fetch_internships", broken_amazon)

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
                "INSERT INTO opportunities (opportunity_id, title, organization, company_tier, category, "
                "short_description, detailed_description, official_registration_url, source_url, verification_date, "
                "status, verification_status, approval_status, content_hash, created_at, updated_at) "
                "VALUES ('SKO-APP', 'Existing Approved', 'Amazon', 'Tier 1', 'Internships', 'Keep me', 'Keep me', "
                "'https://www.amazon.jobs/en/teams/internships-for-students', 'https://www.amazon.jobs', '2026-12-17', "
                "'Open', 'Verified', 'Approved', 'h-app', '2026-12-17', '2026-12-17')"
            )
            conn.commit()

            res = sync_authorized_sources(conn, auto_approve=False)
            assert res["newly_added"] == 1
            assert res["approval_status"] == "Pending"
            amz_h = [s for s in res["source_health"] if "Amazon" in s["source"]][0]
            assert amz_h["status"] == "Failed"

            # Existing approved record preserved untouched
            kept = conn.execute("SELECT approval_status, short_description FROM opportunities WHERE opportunity_id = 'SKO-APP'").fetchone()
            assert kept["approval_status"] == "Approved"
            assert kept["short_description"] == "Keep me"
    finally:
        db_mod.DB_PATH = orig_db_path
        if orig_force is None:
            os.environ.pop("SKILL_ORBIT_FORCE_SQLITE", None)
        else:
            os.environ["SKILL_ORBIT_FORCE_SQLITE"] = orig_force
        if os.path.exists(temp_db):
            os.remove(temp_db)

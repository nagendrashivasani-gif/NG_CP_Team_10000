import os
import tempfile
from apscheduler.schedulers.background import BackgroundScheduler
import httpx

import app.database as db_mod
from app.integrations.base_client import BaseSourceClient
from app.integrations.devpost_client import DevpostClient
from app.integrations.microsoft_client import MicrosoftLearnClient
from app.integrations.rss_clients import OfficialRssClient
from app.scheduler.jobs import configure_scheduler
from app.services.category_normalization import CANONICAL_CATEGORIES, normalize_to_canonical
from app.services.opportunity_sync import dry_run_authorized_sources, sync_authorized_sources


def test_four_category_normalization():
    assert normalize_to_canonical("Skill Development") == "Company Courses"
    assert normalize_to_canonical("Training") == "Company Courses"
    assert normalize_to_canonical("Course") == "Company Courses"
    assert normalize_to_canonical("Internship") == "Internships"
    assert normalize_to_canonical("Event") == "Events"
    assert normalize_to_canonical("Hackathon") == "Hackathons"
    assert normalize_to_canonical(None, "Smart India Hackathon 2026", "") == "Hackathons"
    assert normalize_to_canonical(None, "Summer Intern Program", "") == "Internships"
    assert normalize_to_canonical(None, "Cloud Developer Webinar", "") == "Events"
    assert normalize_to_canonical(None, "Python Fundamentals", "") == "Company Courses"
    for c in CANONICAL_CATEGORIES:
        assert normalize_to_canonical(c) == c


def test_rss_feedparser_and_third_party_filtering(monkeypatch):
    sample_rss = """<?xml version="1.0" encoding="UTF-8"?>
    <rss version="2.0"><channel><title>Official</title>
      <item>
        <title>Official Cloud Developer Workshop</title>
        <link>https://developers.googleblog.com/2026/12/cloud-workshop</link>
        <description>Free student developer workshop on Cloud AI.</description>
      </item>
      <item>
        <title>Unofficial Telegram Link</title>
        <link>https://t.me/spam_channel</link>
        <description>Free internship</description>
      </item>
    </channel></rss>
    """
    client = OfficialRssClient()
    monkeypatch.setattr(client, "fetch_text", lambda url: sample_rss)
    entries = client.fetch_feed_entries("https://developers.googleblog.com/feeds/posts/default?alt=rss")
    assert len(entries) == 2

    # fetch_all should reject t.me and keep official URL
    monkeypatch.setattr(
        "app.integrations.rss_clients.AUTHORIZED_RSS_SOURCES",
        [
            {
                "name": "Google Dev",
                "organization": "Google",
                "tier": "Tier 1",
                "url": "https://developers.googleblog.com/feeds/posts/default?alt=rss",
                "default_category": "Events",
            }
        ],
    )
    items = client.fetch_all(limit_per_feed=5)
    assert len(items) == 1
    assert items[0]["category"] == "Events"
    assert items[0]["official_registration_url"].startswith("https://developers.googleblog.com")


def test_tenacity_retry_on_transient_timeout(monkeypatch):
    attempts = {"count": 0}
    client = BaseSourceClient()

    class DummyResp:
        status_code = 200
        text = "ok"

        def raise_for_status(self):
            return None

    class DummyHttpxClient:
        def __init__(self, *args, **kwargs):
            pass

        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def get(self, url):
            attempts["count"] += 1
            if attempts["count"] < 2:
                raise httpx.TimeoutException("transient timeout")
            return DummyResp()

    monkeypatch.setattr(httpx, "Client", DummyHttpxClient)
    assert client.fetch_text("https://example.com") == "ok"
    assert attempts["count"] == 2


def test_sync_authorized_sources_queues_pending_and_deduplicates(monkeypatch):
    monkeypatch.setattr(
        MicrosoftLearnClient,
        "fetch_courses",
        lambda self, limit=3: [
            {
                "title": "Azure Fundamentals Certification Course",
                "organization": "Microsoft",
                "company_tier": "Tier 1",
                "category": "Company Courses",
                "subcategory": "Official Cloud Course",
                "short_description": "Official Microsoft course",
                "detailed_description": "Official Microsoft course details",
                "duration": "3 hours",
                "cost_type": "Free",
                "registration_fee": "Free",
                "official_registration_url": "https://learn.microsoft.com/en-us/training/courses/az-900t00",
                "source_url": "https://learn.microsoft.com/en-us/training/",
                "skills": ["Azure"],
            }
        ],
    )
    monkeypatch.setattr(OfficialRssClient, "fetch_all", lambda self, limit_per_feed=2: [])

    with tempfile.NamedTemporaryFile(suffix=".db", delete=False) as tf:
        temp_db = tf.name

    orig_db_path = db_mod.DB_PATH
    orig_force = os.environ.get("SKILL_ORBIT_FORCE_SQLITE")
    try:
        os.environ["SKILL_ORBIT_FORCE_SQLITE"] = "1"
        db_mod.DB_PATH = temp_db
        db_mod.init_db()
        with db_mod.db_session() as conn:
            res1 = sync_authorized_sources(conn, auto_approve=False)
            assert res1["newly_added"] == 1
            assert res1["approval_status"] == "Pending"
            row = conn.execute("SELECT category, approval_status FROM opportunities WHERE opportunity_id = ?", (res1["items"][0]["opportunity_id"],)).fetchone()
            assert row["category"] == "Company Courses"
            assert row["approval_status"] == "Pending"

            res2 = sync_authorized_sources(conn, auto_approve=False)
            assert res2["newly_added"] == 0
            assert res2["duplicates_skipped"] == 1
    finally:
        db_mod.DB_PATH = orig_db_path
        if orig_force is None:
            os.environ.pop("SKILL_ORBIT_FORCE_SQLITE", None)
        else:
            os.environ["SKILL_ORBIT_FORCE_SQLITE"] = orig_force
        if os.path.exists(temp_db):
            os.remove(temp_db)


def test_scheduler_configures_non_overlapping_jobs():
    sched = BackgroundScheduler()
    configure_scheduler(sched)
    jobs = {j.id: j for j in sched.get_jobs()}
    assert "official_source_sync" in jobs
    assert "daily_expiry_check" in jobs
    assert jobs["official_source_sync"].max_instances == 1
    assert jobs["daily_expiry_check"].max_instances == 1


def test_devpost_client_and_unsafe_url_rejection(monkeypatch):
    client = DevpostClient()
    monkeypatch.setattr(
        client,
        "fetch_json",
        lambda url: {
            "hackathons": [
                {
                    "title": "Global AI Hackathon",
                    "url": "https://ai-hack.devpost.com/",
                    "organization_name": "Atlassian",
                    "submission_period_dates": "Dec 2026",
                    "displayed_location": {"location": "Online"},
                    "themes": [{"name": "AI"}],
                },
                {
                    "title": "Bad SSRF Hackathon",
                    "url": "http://127.0.0.1:8000/internal",
                    "organization_name": "Bad",
                },
            ]
        },
    )
    items, health = client.fetch_hackathons(limit=5)
    assert health["status"] == "OK"
    assert len(items) == 1
    assert items[0]["category"] == "Hackathons"
    assert items[0]["official_registration_url"] == "https://ai-hack.devpost.com/"


def test_rss_failure_isolation_and_dry_run_no_db_writes(monkeypatch):
    sample_rss = """<?xml version="1.0" encoding="UTF-8"?>
    <rss version="2.0"><channel><title>Official</title>
      <item>
        <title>NVIDIA AI Training Workshop</title>
        <link>https://developer.nvidia.com/blog/ai-workshop</link>
        <description>Free AI training course for students.</description>
      </item>
    </channel></rss>
    """
    monkeypatch.setattr(
        "app.integrations.rss_clients.AUTHORIZED_RSS_SOURCES",
        [
            {"name": "Broken Feed", "organization": "Broken", "tier": "Tier 1", "url": "https://broken.invalid/rss", "default_category": "Events"},
            {"name": "NVIDIA Blog", "organization": "NVIDIA", "tier": "Tier 1", "url": "https://developer.nvidia.com/blog/feed/", "default_category": "Company Courses"},
        ],
    )
    rss_client = OfficialRssClient()

    def fake_fetch_text(url):
        if "broken.invalid" in url:
            raise RuntimeError("Simulated feed timeout")
        return sample_rss

    monkeypatch.setattr(rss_client, "fetch_text", fake_fetch_text)
    items, health = rss_client.fetch_all_with_health(limit_per_feed=2)
    assert len(items) == 1
    assert health[0]["status"] == "Failed"
    assert health[1]["status"] == "OK"

    monkeypatch.setattr(MicrosoftLearnClient, "fetch_courses", lambda self, limit=3: [])
    monkeypatch.setattr(DevpostClient, "fetch_hackathons", lambda self, limit=4: ([], {"source": "Devpost", "organization": "Devpost", "integration_type": "API", "status": "OK", "fetched": 0, "error": None}))
    monkeypatch.setattr(OfficialRssClient, "fetch_all_with_health", lambda self, limit_per_feed=2: (items, health))

    with tempfile.NamedTemporaryFile(suffix=".db", delete=False) as tf:
        temp_db = tf.name

    orig_db_path = db_mod.DB_PATH
    orig_force = os.environ.get("SKILL_ORBIT_FORCE_SQLITE")
    try:
        os.environ["SKILL_ORBIT_FORCE_SQLITE"] = "1"
        db_mod.DB_PATH = temp_db
        db_mod.init_db()
        with db_mod.db_session() as conn:
            before_cnt = conn.execute("SELECT COUNT(*) AS cnt FROM opportunities").fetchone()["cnt"]
            dry = dry_run_authorized_sources(conn)
            after_cnt = conn.execute("SELECT COUNT(*) AS cnt FROM opportunities").fetchone()["cnt"]
            assert dry["dry_run"] is True
            assert dry["would_queue_pending"] == 1
            assert before_cnt == after_cnt
    finally:
        db_mod.DB_PATH = orig_db_path
        if orig_force is None:
            os.environ.pop("SKILL_ORBIT_FORCE_SQLITE", None)
        else:
            os.environ["SKILL_ORBIT_FORCE_SQLITE"] = orig_force
        if os.path.exists(temp_db):
            os.remove(temp_db)

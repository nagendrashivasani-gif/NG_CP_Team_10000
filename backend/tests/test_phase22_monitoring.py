import os
import tempfile

import app.database as db_mod
from app.engine import crawler, search_discovery
from app.integrations.rss_clients import OfficialRssClient, is_real_opportunity_rss_item


def test_rss_opportunity_intent_filter():
    # Legitimate opportunities (even when signal is only in description)
    assert is_real_opportunity_rss_item(
        "Build with Gemini on Campus",
        "Join our free student workshop and register now for hands-on training.",
    ) is True
    assert is_real_opportunity_rss_item(
        "NDC AI 2026 Developer Summit",
        "Join Cisco DevNet at this upcoming conference.",
    ) is True
    # Generic engineering / release / opinion blog posts rejected
    assert is_real_opportunity_rss_item(
        "GitHub availability report: November 2026",
        "Monthly uptime metrics for cloud services.",
    ) is False
    assert is_real_opportunity_rss_item(
        "Announcing ADK for Java 2.0",
        "New graph-based workflows for production JVM agents.",
    ) is False
    assert is_real_opportunity_rss_item(
        "Do inconsistent docs hurt AI coding agents?",
        "An opinion piece on developer documentation quality.",
    ) is False


def test_rss_client_uses_intent_filter(monkeypatch):
    sample_rss = """<?xml version="1.0" encoding="UTF-8"?>
    <rss version="2.0"><channel><title>Official</title>
      <item>
        <title>GitHub availability report: December 2026</title>
        <link>https://github.blog/2026-12-report</link>
        <description>Cloud availability metrics and uptime.</description>
      </item>
      <item>
        <title>Campus Cloud Bootcamp</title>
        <link>https://github.blog/campus-bootcamp</link>
        <description>Free 3-day student training workshop; register now.</description>
      </item>
    </channel></rss>
    """
    monkeypatch.setattr(
        "app.integrations.rss_clients.AUTHORIZED_RSS_SOURCES",
        [
            {
                "name": "GitHub Blog",
                "organization": "GitHub",
                "tier": "Tier 1",
                "url": "https://github.blog/feed/",
                "default_category": "Events",
            }
        ],
    )
    client = OfficialRssClient()
    monkeypatch.setattr(client, "fetch_text", lambda url: sample_rss)
    items, health = client.fetch_all_with_health(limit_per_feed=5)
    assert health[0]["status"] == "OK"
    assert len(items) == 1
    assert items[0]["title"] == "Campus Cloud Bootcamp"


def test_crawler_captures_source_health_and_prevents_notification_flood(monkeypatch):
    alert_calls = []

    def fake_sync(conn, auto_approve=False):
        return {
            "total_fetched": 0,
            "newly_added": 0,
            "duplicates_skipped": 0,
            "approval_status": "Pending",
            "source_health": [
                {"source": "Devpost Open Hackathons API", "status": "Failed", "error": "HTTP 503"},
                {"source": "Microsoft Learn Catalog API", "status": "OK", "error": None},
            ],
            "items": [],
        }

    def failing_email_alert(msg, run_id):
        alert_calls.append((msg, run_id))
        raise RuntimeError("SMTP down")

    monkeypatch.setattr(crawler, "sync_official_feeds_and_apis", fake_sync)
    monkeypatch.setattr(crawler, "notify_admin_sync_failure", failing_email_alert)

    with tempfile.NamedTemporaryFile(suffix=".db", delete=False) as tf:
        temp_db = tf.name

    orig_db_path = db_mod.DB_PATH
    orig_force = os.environ.get("SKILL_ORBIT_FORCE_SQLITE")
    try:
        os.environ["SKILL_ORBIT_FORCE_SQLITE"] = "1"
        db_mod.DB_PATH = temp_db
        db_mod.init_db()
        with db_mod.db_session() as conn:
            run1 = crawler.run_discovery_cycle(conn, crawl_live=False, use_feeds_and_apis=True)
            assert "Failed integrations: Devpost Open Hackathons API (HTTP 503)" in run1["summary"]
            assert len(alert_calls) == 1

            # Second run should NOT flood admin notifications because an unread sync_failure already exists
            run2 = crawler.run_discovery_cycle(conn, crawl_live=False, use_feeds_and_apis=True)
            assert "Failed integrations:" in run2["summary"]
            notif_cnt = conn.execute(
                "SELECT COUNT(*) AS cnt FROM notifications WHERE alert_type = 'sync_failure'"
            ).fetchone()["cnt"]
            assert notif_cnt == 1
    finally:
        db_mod.DB_PATH = orig_db_path
        if orig_force is None:
            os.environ.pop("SKILL_ORBIT_FORCE_SQLITE", None)
        else:
            os.environ["SKILL_ORBIT_FORCE_SQLITE"] = orig_force
        if os.path.exists(temp_db):
            os.remove(temp_db)


def test_crawler_robots_and_search_discovery_reject_unsafe_urls(monkeypatch):
    assert crawler.is_allowed_by_robots("http://127.0.0.1:8000/robots.txt") is False

    monkeypatch.setattr(
        search_discovery,
        "fetch_search_results",
        lambda query, scope="all", timeout=10.0: [
            {"title": "Localhost SSRF", "url": "http://127.0.0.1:8000/admin", "snippet": "internship"},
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
            res = search_discovery.search_official_opportunities("internship", conn)
            assert res == []
    finally:
        db_mod.DB_PATH = orig_db_path
        if orig_force is None:
            os.environ.pop("SKILL_ORBIT_FORCE_SQLITE", None)
        else:
            os.environ["SKILL_ORBIT_FORCE_SQLITE"] = orig_force
        if os.path.exists(temp_db):
            os.remove(temp_db)

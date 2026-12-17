"""Official RSS Feeds, Public APIs, and Website Monitoring Collector for SkillOrbit."""

from datetime import datetime, timezone
import json
import re
from typing import Any, Dict, List, Optional
import xml.etree.ElementTree as ET

import httpx

from .search_discovery import classify_opportunity_category
from .verifier import compute_content_hash, is_blocked_third_party

USER_AGENT = "SkillOrbitBot/1.0 (+https://skillorbit.local/bot)"

OFFICIAL_RSS_FEEDS = [
    {
        "name": "Google Developers Official Blog",
        "organization": "Google",
        "tier": "Tier 1",
        "url": "https://developers.googleblog.com/feeds/posts/default?alt=rss",
        "default_category": "Event",
    },
    {
        "name": "AWS Training & Certification",
        "organization": "Amazon AWS",
        "tier": "Tier 1",
        "url": "https://aws.amazon.com/blogs/training-and-certification/feed/",
        "default_category": "Skill Development",
    },
    {
        "name": "GitHub Official Blog",
        "organization": "GitHub",
        "tier": "Tier 1",
        "url": "https://github.blog/feed/",
        "default_category": "Event",
    },
    {
        "name": "Postman Official Blog",
        "organization": "Postman",
        "tier": "Tier 2",
        "url": "https://blog.postman.com/feed/",
        "default_category": "Skill Development",
    },
]

MS_LEARN_CATALOG_API = "https://learn.microsoft.com/api/catalog/?locale=en-us&type=courses"

OPPORTUNITY_KEYWORDS = (
    "course",
    "training",
    "certification",
    "learn",
    "skill",
    "hackathon",
    "challenge",
    "competition",
    "internship",
    "intern",
    "student",
    "workshop",
    "webinar",
    "summit",
    "conference",
    "developer",
    "ai",
    "cloud",
)


def _strip_html(raw: str) -> str:
    text = re.sub(r"<[^>]+>", " ", raw or "")
    return re.sub(r"\s+", " ", text).strip()


def fetch_microsoft_learn_courses(limit: int = 3, timeout: float = 10.0) -> List[Dict[str, Any]]:
    """Fetch current official courses from Microsoft Learn Catalog API."""
    results: List[Dict[str, Any]] = []
    try:
        with httpx.Client(timeout=timeout, follow_redirects=True, headers={"User-Agent": USER_AGENT}) as client:
            resp = client.get(MS_LEARN_CATALOG_API)
            resp.raise_for_status()
            data = resp.json()
    except Exception:
        return results

    courses = data.get("courses", []) if isinstance(data, dict) else []
    for c in courses:
        if not isinstance(c, dict):
            continue
        title = str(c.get("title") or "").strip()
        url = str(c.get("url") or "").strip()
        if not title or not url.startswith("http") or is_blocked_third_party(url):
            continue
        summary = _strip_html(str(c.get("summary") or f"Official Microsoft Learn course: {title}."))
        duration_hrs = c.get("duration_in_hours")
        duration = f"{duration_hrs} hours" if duration_hrs else "Self-paced"
        levels = c.get("levels") or []
        results.append(
            {
                "title": title[:240],
                "organization": "Microsoft",
                "company_tier": "Tier 1",
                "category": "Skill Development",
                "subcategory": "Official Cloud & Tech Course",
                "short_description": (summary or title)[:340],
                "detailed_description": (summary or title)[:1400],
                "duration": duration,
                "cost_type": "Free",
                "registration_fee": "Free",
                "official_registration_url": url[:490],
                "source_url": "https://learn.microsoft.com/en-us/training/",
                "skills": [str(x).title() for x in levels[:3]] or ["Cloud", "Microsoft Azure"],
            }
        )
        if len(results) >= limit:
            break
    return results


def fetch_official_rss_opportunities(limit_per_feed: int = 2, timeout: float = 10.0) -> List[Dict[str, Any]]:
    """Fetch current official updates/courses/events from verified RSS feeds."""
    collected: List[Dict[str, Any]] = []
    for feed in OFFICIAL_RSS_FEEDS:
        try:
            with httpx.Client(timeout=timeout, follow_redirects=True, headers={"User-Agent": USER_AGENT}) as client:
                resp = client.get(feed["url"])
                resp.raise_for_status()
            root = ET.fromstring(resp.text)
        except Exception:
            continue

        items = root.findall(".//item")
        count = 0
        for item in items:
            title = (item.findtext("title") or "").strip()
            link = (item.findtext("link") or "").strip()
            desc = _strip_html(item.findtext("description") or "")
            if not title or not link.startswith("http") or is_blocked_third_party(link):
                continue

            lower_blob = f"{title} {desc}".lower()
            if not any(kw in lower_blob for kw in OPPORTUNITY_KEYWORDS):
                continue

            cat = classify_opportunity_category(title, desc)
            if cat not in ("Skill Development", "Internship", "Event", "Hackathon"):
                cat = feed["default_category"]

            collected.append(
                {
                    "title": title[:240],
                    "organization": feed["organization"],
                    "company_tier": feed["tier"],
                    "category": cat,
                    "subcategory": f"Official {feed['organization']} Feed",
                    "short_description": (desc or title)[:340],
                    "detailed_description": (desc or title)[:1400],
                    "duration": "Self-paced / Scheduled",
                    "cost_type": "Free",
                    "registration_fee": "Free",
                    "official_registration_url": link[:490],
                    "source_url": feed["url"][:490],
                    "skills": [feed["organization"], cat],
                }
            )
            count += 1
            if count >= limit_per_feed:
                break
    return collected


def sync_official_feeds_and_apis(
    conn: Any,
    auto_approve: bool = False,
) -> Dict[str, Any]:
    """Ingest live opportunities from official RSS feeds and APIs, deduplicating cleanly."""
    now_dt = datetime.now(timezone.utc)
    now_iso = now_dt.isoformat()
    today_str = now_dt.date().isoformat()

    candidates = fetch_microsoft_learn_courses(limit=3) + fetch_official_rss_opportunities(limit_per_feed=2)

    newly_added = 0
    duplicates_skipped = 0
    added_items: List[Dict[str, Any]] = []
    approval_status = "Approved" if auto_approve else "Pending"

    for cand in candidates:
        c_hash = compute_content_hash(cand["title"], cand["organization"], cand["official_registration_url"])
        exists = conn.execute(
            "SELECT id FROM opportunities WHERE content_hash = ? OR (LOWER(title) = LOWER(?) AND LOWER(organization) = LOWER(?))",
            (c_hash, cand["title"], cand["organization"]),
        ).fetchone()
        if exists:
            duplicates_skipped += 1
            continue

        max_row = conn.execute("SELECT COUNT(*) AS cnt FROM opportunities").fetchone()
        opp_id = f"SKO-{(max_row['cnt'] or 0) + 1:04d}"
        # Ensure unique opportunity_id even if rows were deleted
        while conn.execute("SELECT 1 FROM opportunities WHERE opportunity_id = ?", (opp_id,)).fetchone():
            num = int(opp_id.split("-")[1]) + 1
            opp_id = f"SKO-{num:04d}"

        conn.execute(
            """
            INSERT INTO opportunities (
                opportunity_id, title, organization, company_tier, category, subcategory, domain,
                short_description, detailed_description, skills_required, technologies_covered,
                duration, cost_type, registration_fee, official_registration_url, source_url,
                verification_date, last_updated_date, status, verification_status, approval_status,
                content_hash, created_at, updated_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'Open', 'Official source verified', ?, ?, ?, ?)
            """,
            (
                opp_id,
                cand["title"],
                cand["organization"],
                cand["company_tier"],
                cand["category"],
                cand["subcategory"],
                json.dumps(["CSE", "IT", "Software Development"]),
                cand["short_description"],
                cand["detailed_description"],
                json.dumps(cand.get("skills", [])),
                json.dumps(cand.get("skills", [])),
                cand.get("duration", "Not Specified"),
                cand.get("cost_type", "Free"),
                cand.get("registration_fee", "Free"),
                cand["official_registration_url"],
                cand["source_url"],
                today_str,
                today_str,
                approval_status,
                c_hash,
                now_iso,
                now_iso,
            ),
        )
        newly_added += 1
        added_items.append({"opportunity_id": opp_id, "title": cand["title"], "organization": cand["organization"], "category": cand["category"]})

    conn.commit()
    return {
        "total_fetched": len(candidates),
        "newly_added": newly_added,
        "duplicates_skipped": duplicates_skipped,
        "approval_status": approval_status,
        "items": added_items,
    }

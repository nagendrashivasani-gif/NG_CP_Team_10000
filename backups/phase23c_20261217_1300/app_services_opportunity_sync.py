"""Opportunity synchronization pipeline service."""

from datetime import datetime, timezone
import json
from typing import Any, Dict, List, Tuple

from ..engine.verifier import compute_content_hash, is_blocked_third_party, is_safe_public_url
from .category_normalization import normalize_to_canonical
from .deduplication import is_duplicate_opportunity


def _collect_from_all_authorized_clients() -> Tuple[List[Dict[str, Any]], List[Dict[str, Any]]]:
    from ..integrations.amazon_client import AmazonJobsClient
    from ..integrations.devpost_client import DevpostClient
    from ..integrations.microsoft_client import MicrosoftLearnClient
    from ..integrations.rss_clients import OfficialRssClient

    candidates: List[Dict[str, Any]] = []
    source_health: List[Dict[str, Any]] = []

    # 1. Microsoft Learn Catalog API (isolated)
    ms_health = {
        "source": "Microsoft Learn Catalog API",
        "organization": "Microsoft",
        "integration_type": "API",
        "status": "OK",
        "fetched": 0,
        "error": None,
    }
    try:
        ms_items = MicrosoftLearnClient().fetch_courses(limit=3)
        ms_health["fetched"] = len(ms_items)
        candidates.extend(ms_items)
    except Exception as exc:
        ms_health["status"] = "Failed"
        ms_health["error"] = str(exc)[:100]
    source_health.append(ms_health)

    # 2. Official RSS/Atom Feeds (isolated per feed)
    rss_items, rss_health = OfficialRssClient().fetch_all_with_health(limit_per_feed=2)
    candidates.extend(rss_items)
    source_health.extend(rss_health)

    # 3. Devpost Open Hackathons API (isolated)
    try:
        dp_items, dp_health = DevpostClient().fetch_hackathons(limit=4)
        candidates.extend(dp_items)
        source_health.append(dp_health)
    except Exception as exc:
        source_health.append(
            {
                "source": "Devpost Open Hackathons API",
                "organization": "Devpost",
                "integration_type": "API",
                "status": "Failed",
                "fetched": 0,
                "error": str(exc)[:100],
            }
        )

    # 4. Amazon Jobs Search API (India Internships, isolated)
    try:
        amz_items, amz_health = AmazonJobsClient().fetch_internships(country="IND", limit=10)
        candidates.extend(amz_items)
        source_health.append(amz_health)
    except Exception as exc:
        source_health.append(
            {
                "source": "Amazon Jobs Search API (India Internships)",
                "organization": "Amazon",
                "integration_type": "API",
                "status": "Failed",
                "fetched": 0,
                "error": str(exc)[:100],
            }
        )

    return candidates, source_health


def dry_run_authorized_sources(conn: Any) -> Dict[str, Any]:
    """Read-only discovery dry run: fetches, validates, normalizes, and checks duplicates without DB writes."""
    candidates, source_health = _collect_from_all_authorized_clients()
    new_candidates: List[Dict[str, Any]] = []
    duplicates_skipped = 0
    unsafe_rejected = 0
    by_category: Dict[str, int] = {}

    for cand in candidates:
        url = cand.get("official_registration_url", "")
        safe, _ = is_safe_public_url(url)
        if not safe or is_blocked_third_party(url):
            unsafe_rejected += 1
            continue
        canonical_cat = normalize_to_canonical(
            cand.get("category"), cand.get("title", ""), cand.get("short_description", "")
        )
        if is_duplicate_opportunity(conn, cand["title"], cand["organization"], url):
            duplicates_skipped += 1
            continue
        by_category[canonical_cat] = by_category.get(canonical_cat, 0) + 1
        new_candidates.append({**cand, "category": canonical_cat})

    return {
        "dry_run": True,
        "sources_checked": len(source_health),
        "working_sources": sum(1 for s in source_health if s["status"] == "OK"),
        "failed_sources": [s for s in source_health if s["status"] != "OK"],
        "total_fetched": len(candidates),
        "would_queue_pending": len(new_candidates),
        "duplicates_skipped": duplicates_skipped,
        "unsafe_rejected": unsafe_rejected,
        "category_distribution": by_category,
        "source_health": source_health,
    }


def sync_authorized_sources(
    conn: Any,
    auto_approve: bool = False,
) -> Dict[str, Any]:
    """Collect, normalize, deduplicate, and queue opportunities as Pending by default."""
    now_dt = datetime.now(timezone.utc)
    now_iso = now_dt.isoformat()
    today_str = now_dt.date().isoformat()

    candidates, source_health = _collect_from_all_authorized_clients()

    newly_added = 0
    duplicates_skipped = 0
    added_items: List[Dict[str, Any]] = []
    approval_status = "Approved" if auto_approve else "Pending"

    for cand in candidates:
        url = cand["official_registration_url"]
        safe, _ = is_safe_public_url(url)
        if not safe or is_blocked_third_party(url):
            continue
        canonical_cat = normalize_to_canonical(
            cand.get("category"), cand.get("title", ""), cand.get("short_description", "")
        )
        if is_duplicate_opportunity(conn, cand["title"], cand["organization"], url):
            duplicates_skipped += 1
            continue

        c_hash = compute_content_hash(cand["title"], cand["organization"], url)
        max_row = conn.execute("SELECT COUNT(*) AS cnt FROM opportunities").fetchone()
        opp_id = f"SKO-{(max_row['cnt'] or 0) + 1:04d}"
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
                canonical_cat,
                cand.get("subcategory", "Official Program"),
                json.dumps(["CSE", "IT", "Software Development"]),
                cand["short_description"],
                cand["detailed_description"],
                json.dumps(cand.get("skills", [])),
                json.dumps(cand.get("skills", [])),
                cand.get("duration", "Not Specified"),
                cand.get("cost_type", "Free"),
                cand.get("registration_fee", "Free"),
                url,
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
        added_items.append(
            {
                "opportunity_id": opp_id,
                "title": cand["title"],
                "organization": cand["organization"],
                "category": canonical_cat,
            }
        )

    conn.commit()
    return {
        "total_fetched": len(candidates),
        "newly_added": newly_added,
        "duplicates_skipped": duplicates_skipped,
        "approval_status": approval_status,
        "source_health": source_health,
        "items": added_items,
    }

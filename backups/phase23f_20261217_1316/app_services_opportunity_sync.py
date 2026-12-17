"""Opportunity synchronization pipeline service."""

from datetime import datetime, timezone
import json
from typing import Any, Dict, List, Tuple

from ..engine.verifier import compute_content_hash, is_blocked_third_party, is_safe_public_url
from .category_normalization import normalize_to_canonical
from .deduplication import is_duplicate_opportunity
from .verification_engine import (
    CLASSIFICATION_DUPLICATE,
    CLASSIFICATION_EXPIRED,
    CLASSIFICATION_NEEDS_REVIEW,
    CLASSIFICATION_REJECTED,
    CLASSIFICATION_VERIFIED_HIGH,
    evaluate_opportunity_candidate,
    is_auto_approval_enabled,
)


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
    """Read-only discovery dry run: fetches, normalizes, scores, and classifies without DB writes."""
    candidates, source_health = _collect_from_all_authorized_clients()
    evaluated_candidates: List[Dict[str, Any]] = []
    by_category: Dict[str, int] = {}
    counts = {
        CLASSIFICATION_VERIFIED_HIGH: 0,
        CLASSIFICATION_NEEDS_REVIEW: 0,
        CLASSIFICATION_REJECTED: 0,
        CLASSIFICATION_EXPIRED: 0,
        CLASSIFICATION_DUPLICATE: 0,
        "auto_approval_eligible": 0,
    }

    for cand in candidates:
        canonical_cat = normalize_to_canonical(
            cand.get("category"), cand.get("title", ""), cand.get("short_description", "")
        )
        normalized_cand = {**cand, "category": canonical_cat}
        eval_res = evaluate_opportunity_candidate(
            normalized_cand, conn, dry_run=True, authorized_client=True
        )
        counts[eval_res["classification"]] = counts.get(eval_res["classification"], 0) + 1
        if eval_res["auto_approval_eligible"]:
            counts["auto_approval_eligible"] += 1
        if eval_res["classification"] in (CLASSIFICATION_VERIFIED_HIGH, CLASSIFICATION_NEEDS_REVIEW):
            by_category[canonical_cat] = by_category.get(canonical_cat, 0) + 1
        evaluated_candidates.append(eval_res)

    return {
        "dry_run": True,
        "auto_approval_enabled": is_auto_approval_enabled(),
        "sources_checked": len(source_health),
        "working_sources": sum(1 for s in source_health if s["status"] == "OK"),
        "failed_sources": [s for s in source_health if s["status"] != "OK"],
        "total_fetched": len(candidates),
        "would_queue_pending": counts[CLASSIFICATION_VERIFIED_HIGH] + counts[CLASSIFICATION_NEEDS_REVIEW],
        "auto_approval_eligible": counts["auto_approval_eligible"],
        "verified_high_confidence": counts[CLASSIFICATION_VERIFIED_HIGH],
        "needs_admin_review": counts[CLASSIFICATION_NEEDS_REVIEW],
        "rejected_untrusted": counts[CLASSIFICATION_REJECTED],
        "expired_count": counts[CLASSIFICATION_EXPIRED],
        "duplicates_skipped": counts[CLASSIFICATION_DUPLICATE],
        "unsafe_rejected": counts[CLASSIFICATION_REJECTED],
        "category_distribution": by_category,
        "source_health": source_health,
        "evaluated_candidates": evaluated_candidates,
    }


def sync_authorized_sources(
    conn: Any,
    auto_approve: bool = False,
) -> Dict[str, Any]:
    """Collect, verify, normalize, deduplicate, and queue opportunities as Pending by default."""
    now_dt = datetime.now(timezone.utc)
    now_iso = now_dt.isoformat()
    today_str = now_dt.date().isoformat()

    candidates, source_health = _collect_from_all_authorized_clients()

    newly_added = 0
    duplicates_skipped = 0
    rejected_count = 0
    expired_count = 0
    added_items: List[Dict[str, Any]] = []
    allow_auto = bool(auto_approve and is_auto_approval_enabled())

    for cand in candidates:
        url = cand.get("official_registration_url", "")
        canonical_cat = normalize_to_canonical(
            cand.get("category"), cand.get("title", ""), cand.get("short_description", "")
        )
        normalized_cand = {**cand, "category": canonical_cat}
        eval_res = evaluate_opportunity_candidate(
            normalized_cand, conn, dry_run=not allow_auto, authorized_client=True
        )

        if eval_res["classification"] == CLASSIFICATION_DUPLICATE:
            duplicates_skipped += 1
            continue
        if eval_res["classification"] == CLASSIFICATION_EXPIRED:
            expired_count += 1
            continue
        if eval_res["classification"] == CLASSIFICATION_REJECTED:
            rejected_count += 1
            continue

        row_approval = "Approved" if (allow_auto and eval_res["auto_approval_eligible"]) else "Pending"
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
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'Open', ?, ?, ?, ?, ?)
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
                f"{eval_res['classification']} (Score: {eval_res['verification_score']}/100)",
                row_approval,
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
                "verification_score": eval_res["verification_score"],
                "classification": eval_res["classification"],
                "approval_status": row_approval,
            }
        )

    conn.commit()
    return {
        "total_fetched": len(candidates),
        "newly_added": newly_added,
        "duplicates_skipped": duplicates_skipped,
        "rejected_untrusted": rejected_count,
        "expired_skipped": expired_count,
        "approval_status": "Approved (Auto)" if allow_auto else "Pending",
        "source_health": source_health,
        "items": added_items,
    }

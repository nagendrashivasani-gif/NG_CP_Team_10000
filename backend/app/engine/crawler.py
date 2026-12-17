"""Ethical Discovery & Monitoring Engine for Skill Orbit."""

from datetime import datetime, timezone
import json
from typing import Any, Dict, List
from urllib.parse import urljoin, urlparse
from urllib.robotparser import RobotFileParser

import httpx
from bs4 import BeautifulSoup

from ..database import insert_and_get_id
from ..services.category_normalization import normalize_to_canonical
from ..services.deduplication import is_duplicate_opportunity
from ..services.email_service import notify_admin_sync_failure
from .feeds_and_apis import sync_official_feeds_and_apis
from .search_discovery import classify_opportunity_category, ingest_search_discoveries
from .verifier import (
    compute_content_hash,
    evaluate_deadline_status,
    is_blocked_third_party,
    is_safe_public_url,
    safe_http_get,
)

USER_AGENT = "SkillOrbitBot/1.0 (+https://skillorbit.local/bot)"


def is_allowed_by_robots(portal_url: str) -> bool:
    """Check robots.txt politely before fetching a portal."""
    safe, _ = is_safe_public_url(portal_url)
    if not safe:
        return False
    parsed = urlparse(portal_url)
    robots_url = f"{parsed.scheme}://{parsed.netloc}/robots.txt"
    rp = RobotFileParser()
    try:
        resp = safe_http_get(robots_url, timeout=5.0, headers={"User-Agent": USER_AGENT}, max_redirects=5)
        if resp.status_code == 200:
            rp.parse(resp.text.splitlines())
            return rp.can_fetch(USER_AGENT, portal_url)
    except Exception:
        return False
    return True


def extract_json_ld_opportunities(soup: BeautifulSoup, source: Any) -> List[dict]:
    """Extract structured JobPosting or Event schema.org items if present on official pages."""
    results: List[dict] = []
    for script in soup.find_all("script", type="application/ld+json"):
        try:
            data = json.loads(script.string or "{}")
        except Exception:
            continue

        items = data if isinstance(data, list) else [data]
        for item in items:
            if not isinstance(item, dict):
                continue
            item_type = str(item.get("@type", ""))
            if item_type not in ("JobPosting", "Event", "Course", "EducationalOccupationalProgram"):
                continue

            title = str(item.get("title") or item.get("name") or "").strip()
            if not title:
                continue

            url = str(item.get("url") or source["portal_url"]).strip()
            if url.startswith("/"):
                url = urljoin(source["portal_url"], url)
            if is_blocked_third_party(url):
                continue

            desc = str(item.get("description") or "Not Specified").strip()
            deadline = str(item.get("validThrough") or item.get("endDate") or "Not Specified")[:10]
            category = normalize_to_canonical(
                "Events" if item_type == "Event" else None,
                title,
                desc,
            )

            results.append(
                {
                    "title": title[:250],
                    "organization": source["organization"],
                    "company_tier": source["tier"],
                    "category": category,
                    "short_description": desc[:350],
                    "detailed_description": desc[:1500],
                    "application_deadline": deadline if len(deadline) == 10 else "Not Specified",
                    "official_registration_url": url[:490],
                    "source_url": source["portal_url"][:490],
                }
            )
    return results


def run_discovery_cycle(
    conn: Any,
    crawl_live: bool = False,
    max_sources: int = 5,
    use_search_engine: bool = False,
    use_feeds_and_apis: bool = False,
) -> Dict:
    """Run the Daily Opportunity Discovery Engine cycle."""
    now_dt = datetime.now(timezone.utc)
    now_iso = now_dt.isoformat()
    today_str = now_dt.date().isoformat()

    run_id = insert_and_get_id(
        conn,
        "INSERT INTO discovery_run_logs (started_at) VALUES (?)",
        (now_iso,),
    )

    updated_count = 0
    closing_soon_count = 0
    expired_marked = 0
    new_discovered = 0
    duplicates_skipped = 0
    sources_checked = 0

    # 1. Deadline tracking & expiry management
    opps = conn.execute(
        "SELECT id, opportunity_id, title, organization, application_deadline, status FROM opportunities"
    ).fetchall()
    for opp in opps:
        new_status = evaluate_deadline_status(opp["application_deadline"], opp["status"])
        if new_status != opp["status"]:
            conn.execute(
                "UPDATE opportunities SET status = ?, last_updated_date = ?, updated_at = ? WHERE id = ?",
                (new_status, today_str, now_iso, opp["id"]),
            )
            updated_count += 1
            if new_status == "Closed":
                expired_marked += 1
            elif new_status == "Closing Soon":
                closing_soon_count += 1
                existing_alert = conn.execute(
                    "SELECT id FROM notifications WHERE opportunity_id = ? AND alert_type = 'closing_soon'",
                    (opp["opportunity_id"],),
                ).fetchone()
                if not existing_alert:
                    conn.execute(
                        """
                        INSERT INTO notifications (audience, alert_type, title, message, opportunity_id, is_read, created_at)
                        VALUES (?, ?, ?, ?, ?, 0, ?)
                        """,
                        (
                            "student",
                            "closing_soon",
                            f"Closing Soon: {opp['title']}",
                            f"{opp['organization']} opportunity closes on {opp['application_deadline']}. Apply on the official portal before the deadline.",
                            opp["opportunity_id"],
                            now_iso,
                        ),
                    )
        elif opp["status"] == "Closing Soon":
            closing_soon_count += 1

    # 2. Optional live crawl of official portals
    if crawl_live:
        active_sources = conn.execute(
            "SELECT * FROM source_registry WHERE is_active = 1 ORDER BY COALESCE(last_checked_at, '') ASC LIMIT ?",
            (max_sources,),
        ).fetchall()
        for src in active_sources:
            sources_checked += 1
            if not is_allowed_by_robots(src["portal_url"]):
                conn.execute(
                    "UPDATE source_registry SET last_checked_at = ?, last_status = ? WHERE id = ?",
                    (now_iso, "Skipped (robots.txt)", src["id"]),
                )
                continue
            try:
                resp = safe_http_get(
                    src["portal_url"],
                    timeout=8.0,
                    headers={"User-Agent": USER_AGENT},
                    max_redirects=5,
                )
                if resp.status_code >= 400:
                    conn.execute(
                        "UPDATE source_registry SET last_checked_at = ?, last_status = ? WHERE id = ?",
                        (now_iso, f"HTTP {resp.status_code}", src["id"]),
                    )
                    continue
                conn.execute(
                    "UPDATE source_registry SET last_checked_at = ?, last_status = ? WHERE id = ?",
                    (now_iso, f"OK ({resp.status_code})", src["id"]),
                )
                soup = BeautifulSoup(resp.text, "html.parser")
                candidates = extract_json_ld_opportunities(soup, src)
                for cand in candidates:
                    if is_duplicate_opportunity(
                        conn, cand["title"], cand["organization"], cand["official_registration_url"]
                    ):
                        duplicates_skipped += 1
                        continue
                    c_hash = compute_content_hash(
                        cand["title"], cand["organization"], cand["official_registration_url"]
                    )

                    total = conn.execute("SELECT COUNT(*) AS cnt FROM opportunities").fetchone()["cnt"]
                    opp_id = f"SKO-{total + 1:04d}"
                    conn.execute(
                        """
                        INSERT INTO opportunities (
                            opportunity_id, title, organization, company_tier, category, domain,
                            short_description, detailed_description, application_deadline,
                            official_registration_url, source_url, verification_date, last_updated_date,
                            status, verification_status, approval_status, content_hash, created_at, updated_at
                        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'Open', 'Official source verified', 'Pending', ?, ?, ?)
                        """,
                        (
                            opp_id,
                            cand["title"],
                            cand["organization"],
                            cand["company_tier"],
                            cand["category"],
                            json.dumps(["Software Development"]),
                            cand["short_description"],
                            cand["detailed_description"],
                            cand["application_deadline"],
                            cand["official_registration_url"],
                            cand["source_url"],
                            today_str,
                            today_str,
                            c_hash,
                            now_iso,
                            now_iso,
                        ),
                    )
                    conn.execute(
                        "UPDATE source_registry SET opportunities_found = opportunities_found + 1 WHERE id = ?",
                        (src["id"],),
                    )
                    new_discovered += 1
                    conn.execute(
                        """
                        INSERT INTO notifications (audience, alert_type, title, message, opportunity_id, is_read, created_at)
                        VALUES (?, ?, ?, ?, ?, 0, ?)
                        """,
                        (
                            "admin",
                            "new_discovery",
                            f"Pending Review: {cand['title']}",
                            f"Discovered from {src['name']}. Verify details before publishing to students.",
                            opp_id,
                            now_iso,
                        ),
                    )
            except Exception as exc:
                conn.execute(
                    "UPDATE source_registry SET last_checked_at = ?, last_status = ? WHERE id = ?",
                    (now_iso, f"Error: {str(exc)[:60]}", src["id"]),
                )

    # 3. Optional search-engine discovery across official company & gov portals
    if use_search_engine:
        for q, hint in [
            ("internship students apply", "Internship"),
            ("free skill development course certification", "Skill Development"),
            ("hackathon coding competition", "Hackathon"),
            ("student workshop webinar summit", "Event"),
        ]:
            try:
                res = ingest_search_discoveries(conn, query=q, scope="all", category_hint=hint, max_results=5)
                new_discovered += res["newly_queued"]
                duplicates_skipped += res["duplicates_skipped"]
            except Exception:
                continue

    # 4. Official RSS feeds & public APIs (MS Learn Catalog, Google Dev, AWS Training, GitHub, Postman)
    failed_sources: List[Dict[str, Any]] = []
    if use_feeds_and_apis or crawl_live:
        try:
            feed_res = sync_official_feeds_and_apis(conn, auto_approve=False)
            new_discovered += feed_res["newly_added"]
            duplicates_skipped += feed_res["duplicates_skipped"]
            failed_sources = [
                s for s in feed_res.get("source_health", [])
                if s.get("status") not in ("OK", None)
            ]
        except Exception as exc:
            failed_sources = [{"source": "sync_official_feeds_and_apis", "error": str(exc)[:100]}]

    finished_iso = datetime.now(timezone.utc).isoformat()
    summary = (
        f"Checked {sources_checked} portals; {new_discovered} new pending review; "
        f"{closing_soon_count} closing within 7 days; {expired_marked} marked closed; "
        f"{duplicates_skipped} duplicates skipped."
    )
    if failed_sources:
        fail_names = ", ".join(
            f"{s.get('source', 'unknown')} ({s.get('error') or s.get('status')})"
            for s in failed_sources[:5]
        )
        summary = f"{summary} Failed integrations: {fail_names}."

        existing_fail_notif = conn.execute(
            "SELECT id FROM notifications WHERE audience = 'admin' AND alert_type = 'sync_failure' AND is_read = 0"
        ).fetchone()
        if not existing_fail_notif:
            conn.execute(
                """
                INSERT INTO notifications (audience, alert_type, title, message, opportunity_id, is_read, created_at)
                VALUES ('admin', 'sync_failure', ?, ?, NULL, 0, ?)
                """,
                (
                    f"Source Sync Warning ({len(failed_sources)} failed)",
                    f"Failed integrations during sync: {fail_names}",
                    now_iso,
                ),
            )
        try:
            notify_admin_sync_failure(f"Failed integrations: {fail_names}", str(run_id))
        except Exception:
            pass
    conn.execute(
        """
        UPDATE discovery_run_logs
        SET finished_at = ?, sources_checked = ?, new_discovered = ?, updated_count = ?,
            closing_soon_count = ?, expired_marked = ?, duplicates_skipped = ?, summary = ?
        WHERE id = ?
        """,
        (
            finished_iso,
            sources_checked,
            new_discovered,
            updated_count,
            closing_soon_count,
            expired_marked,
            duplicates_skipped,
            summary,
            run_id,
        ),
    )
    conn.commit()
    row = conn.execute("SELECT * FROM discovery_run_logs WHERE id = ?", (run_id,)).fetchone()
    return dict(row)

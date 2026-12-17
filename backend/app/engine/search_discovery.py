"""Search-Engine-Powered Official Opportunity Discovery for SkillOrbit.

Queries public web search across verified Tier 1, Tier 2, and Government of India
domains, strictly rejects third-party/unofficial URLs, classifies opportunities into
SkillOrbit's four supported categories, and queues new discoveries for review.
"""

from datetime import datetime, timezone
import json
import re
from typing import Any, Dict, List, Optional
from urllib.parse import parse_qs, unquote, urlparse

import httpx
from bs4 import BeautifulSoup

from ..services.category_normalization import normalize_to_canonical
from ..services.deduplication import is_duplicate_opportunity
from .verifier import (
    compute_content_hash,
    is_blocked_third_party,
    is_safe_public_url,
    match_official_source,
)

DDG_HTML_URL = "https://html.duckduckgo.com/html/"
SEARCH_USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36"
)

GOV_SITE_FILTER = (
    "site:aicte-india.org OR site:sih.gov.in OR site:isro.gov.in OR "
    "site:drdo.gov.in OR site:skillindiadigital.gov.in OR site:mygov.in OR "
    "site:ncs.gov.in OR site:startupindia.gov.in"
)

CORP_SITE_FILTER = (
    "site:careers.google.com OR site:careers.microsoft.com OR site:amazon.jobs OR "
    "site:tcsion.com OR site:infosys.com OR site:skillsbuild.org OR "
    "site:ibm.com/careers OR site:postman.com/student-program"
)


def _unwrap_ddg_url(raw_href: str) -> str:
    """Extract the real destination URL from a DuckDuckGo redirect link."""
    if not raw_href:
        return ""
    href = raw_href.strip()
    if href.startswith("//"):
        href = "https:" + href
    parsed = urlparse(href)
    if "duckduckgo.com" in parsed.netloc and parsed.path.startswith("/l/"):
        qs = parse_qs(parsed.query)
        if "uddg" in qs and qs["uddg"]:
            return unquote(qs["uddg"][0])
    return href


def classify_opportunity_category(title: str, snippet: str, hint: Optional[str] = None) -> str:
    """Classify an opportunity into one of SkillOrbit's four canonical categories."""
    return normalize_to_canonical(hint, title, snippet)


def _extract_deadline_from_text(text: str) -> str:
    """Extract an ISO YYYY-MM-DD date if explicitly present in snippet text."""
    m = re.search(r"\b(20\d{2}-\d{2}-\d{2})\b", text or "")
    if m:
        return m.group(1)
    return "Not Specified"


def _infer_org_name(matched_source: Optional[str], url: str) -> str:
    if matched_source:
        return matched_source.split(" - ")[0].split("(")[0].strip()
    host = urlparse(url).netloc.lower().lstrip("www.")
    return host.split(".")[0].upper() if host else "Official Organization"


def fetch_search_results(
    query: str,
    scope: str = "all",
    timeout: float = 10.0,
) -> List[Dict[str, str]]:
    """Run a scoped search query against DuckDuckGo HTML and return raw results."""
    clean_q = (query or "").strip() or "student internship course hackathon"
    if scope == "government":
        scoped_q = f"({GOV_SITE_FILTER}) {clean_q}"
    elif scope == "company":
        scoped_q = f"({CORP_SITE_FILTER}) {clean_q}"
    else:
        scoped_q = f"({GOV_SITE_FILTER} OR {CORP_SITE_FILTER}) {clean_q}"

    with httpx.Client(timeout=timeout, follow_redirects=True, headers={"User-Agent": SEARCH_USER_AGENT}) as client:
        resp = client.post(DDG_HTML_URL, data={"q": scoped_q})
        resp.raise_for_status()

    soup = BeautifulSoup(resp.text, "html.parser")
    raw_items: List[Dict[str, str]] = []
    for result_el in soup.select(".result"):
        link_el = result_el.select_one(".result__a")
        if not link_el:
            continue
        title = link_el.get_text(" ", strip=True)
        url = _unwrap_ddg_url(link_el.get("href") or "")
        snippet_el = result_el.select_one(".result__snippet")
        snippet = snippet_el.get_text(" ", strip=True) if snippet_el else ""
        if title and url.startswith("http"):
            raw_items.append({"title": title, "url": url, "snippet": snippet})
    return raw_items


def search_official_opportunities(
    query: str,
    conn: Any,
    scope: str = "all",
    category_hint: Optional[str] = None,
    max_results: int = 12,
) -> List[Dict[str, Any]]:
    """Search official company/government sites and return verified candidate opportunities."""
    raw_items = fetch_search_results(query=query, scope=scope)
    verified: List[Dict[str, Any]] = []
    seen_hashes = set()

    for item in raw_items:
        url = item["url"]
        safe, _ = is_safe_public_url(url)
        if not safe or is_blocked_third_party(url):
            continue
        is_official, matched_source, matched_tier = match_official_source(url, conn)
        if not is_official:
            continue

        title = item["title"][:240]
        snippet = item["snippet"] or f"Official opportunity discovered via search on {matched_source or url}."
        org = _infer_org_name(matched_source, url)
        category = classify_opportunity_category(title, snippet, hint=category_hint)
        c_hash = compute_content_hash(title, org, url)
        if c_hash in seen_hashes:
            continue
        seen_hashes.add(c_hash)

        verified.append(
            {
                "title": title,
                "organization": org,
                "company_tier": matched_tier or "Government",
                "category": category,
                "short_description": snippet[:350],
                "detailed_description": snippet[:1500],
                "application_deadline": _extract_deadline_from_text(snippet),
                "official_registration_url": url[:490],
                "source_url": url[:490],
                "matched_source": matched_source,
                "content_hash": c_hash,
            }
        )
        if len(verified) >= max_results:
            break

    return verified


def ingest_search_discoveries(
    conn: Any,
    query: str = "student internship course hackathon",
    scope: str = "all",
    category_hint: Optional[str] = None,
    max_results: int = 10,
) -> Dict[str, Any]:
    """Discover official opportunities via search engine and queue new ones as Pending."""
    now_dt = datetime.now(timezone.utc)
    now_iso = now_dt.isoformat()
    today_str = now_dt.date().isoformat()

    candidates = search_official_opportunities(
        query=query,
        conn=conn,
        scope=scope,
        category_hint=category_hint,
        max_results=max_results,
    )

    newly_queued = 0
    duplicates_skipped = 0
    queued_items: List[Dict[str, Any]] = []

    for cand in candidates:
        if is_duplicate_opportunity(
            conn, cand["title"], cand["organization"], cand["official_registration_url"]
        ):
            duplicates_skipped += 1
            continue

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
                cand["content_hash"],
                now_iso,
                now_iso,
            ),
        )
        conn.execute(
            """
            INSERT INTO notifications (audience, alert_type, title, message, opportunity_id, is_read, created_at)
            VALUES (?, ?, ?, ?, ?, 0, ?)
            """,
            (
                "admin",
                "new_discovery",
                f"Search Discovery Pending: {cand['title']}",
                f"Found via official search engine query '{query}' ({cand['organization']}).",
                opp_id,
                now_iso,
            ),
        )
        newly_queued += 1
        queued_items.append({"opportunity_id": opp_id, **cand})

    conn.commit()
    return {
        "query": query,
        "scope": scope,
        "total_verified": len(candidates),
        "newly_queued": newly_queued,
        "duplicates_skipped": duplicates_skipped,
        "items": queued_items,
    }

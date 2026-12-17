"""Official Google, Microsoft, AWS, NVIDIA, Cisco, GitHub & Postman RSS/Atom feed clients."""

import re
import time
from datetime import datetime, timezone
from typing import Any, Dict, List, Tuple

from .base_client import BaseSourceClient
from ..engine.verifier import is_blocked_third_party, is_safe_public_url
from ..services.category_normalization import normalize_to_canonical

EXPLICIT_OPPORTUNITY_SIGNALS = (
    "course", "courses", "training", "certification", "certified",
    "bootcamp", "workshop", "webinar", "seminar", "conference",
    "summit", "hackathon", "ideathon", "challenge", "competition",
    "internship", "intern", "fellowship", "apprenticeship",
    "register now", "registration", "apply now", "enroll",
)

NON_OPPORTUNITY_TITLE_MARKERS = (
    "availability report",
    "release notes",
    "changelog",
    "weekly roundup",
)


def is_real_opportunity_rss_item(title: str, description: str) -> bool:
    """Require explicit course/event/hackathon/internship signals across title + description."""
    title_l = (title or "").lower()
    blob = f"{title} {description}".lower()
    if any(marker in title_l for marker in NON_OPPORTUNITY_TITLE_MARKERS):
        return False
    return any(sig in blob for sig in EXPLICIT_OPPORTUNITY_SIGNALS)

AUTHORIZED_RSS_SOURCES = [
    {
        "name": "Google Developers Official Blog",
        "organization": "Google",
        "tier": "Tier 1",
        "url": "https://developers.googleblog.com/feeds/posts/default?alt=rss",
        "default_category": "Events",
    },
    {
        "name": "Google Cloud Official Blog",
        "organization": "Google",
        "tier": "Tier 1",
        "url": "https://cloudblog.withgoogle.com/rss/",
        "default_category": "Company Courses",
    },
    {
        "name": "AWS Training & Certification",
        "organization": "Amazon AWS",
        "tier": "Tier 1",
        "url": "https://aws.amazon.com/blogs/training-and-certification/feed/",
        "default_category": "Company Courses",
    },
    {
        "name": "Microsoft DevBlogs",
        "organization": "Microsoft",
        "tier": "Tier 1",
        "url": "https://devblogs.microsoft.com/feed/",
        "default_category": "Events",
    },
    {
        "name": "NVIDIA Developer Blog",
        "organization": "NVIDIA",
        "tier": "Tier 1",
        "url": "https://developer.nvidia.com/blog/feed/",
        "default_category": "Company Courses",
    },
    {
        "name": "Cisco Official Blog",
        "organization": "Cisco",
        "tier": "Tier 1",
        "url": "https://blogs.cisco.com/feed",
        "default_category": "Events",
    },
    {
        "name": "GitHub Official Blog",
        "organization": "GitHub",
        "tier": "Tier 1",
        "url": "https://github.blog/feed/",
        "default_category": "Events",
    },
    {
        "name": "Postman Official Blog",
        "organization": "Postman",
        "tier": "Tier 2",
        "url": "https://blog.postman.com/feed/",
        "default_category": "Company Courses",
    },
    {
        "name": "Google Research Blog",
        "organization": "Google",
        "tier": "Tier 1",
        "url": "https://research.google/blog/rss/",
        "default_category": "Events",
    },
    {
        "name": "AWS Developer Blog",
        "organization": "Amazon AWS",
        "tier": "Tier 1",
        "url": "https://aws.amazon.com/blogs/developer/feed/",
        "default_category": "Company Courses",
    },
]

UNSUPPORTED_RSS_SOURCES = [
    {
        "name": "Salesforce Developers Blog",
        "organization": "Salesforce",
        "url": "https://developer.salesforce.com/blogs/feed",
        "status": "Blocked",
        "reason": "HTTP 403 Forbidden for automated bot User-Agent",
    },
    {
        "name": "Oracle Developers RSS",
        "organization": "Oracle",
        "url": "https://blogs.oracle.com/developers/rss",
        "status": "Blocked",
        "reason": "HTTP 403 Forbidden (automated feed access blocked)",
    },
    {
        "name": "AICTE Official RSS",
        "organization": "AICTE",
        "url": "https://www.aicte-india.org/rss.xml",
        "status": "Unsupported",
        "reason": "Connection refused / no active RSS feed endpoint",
    },
]


def _strip_html(raw: str) -> str:
    return re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", raw or "")).strip()


class OfficialRssClient(BaseSourceClient):
    """Fetches student-relevant opportunities from authorized official RSS/Atom feeds."""

    def fetch_all_with_health(
        self, limit_per_feed: int = 2
    ) -> Tuple[List[Dict[str, Any]], List[Dict[str, Any]]]:
        collected: List[Dict[str, Any]] = []
        health_list: List[Dict[str, Any]] = []

        for feed in AUTHORIZED_RSS_SOURCES:
            started = time.perf_counter()
            checked_at = datetime.now(timezone.utc).isoformat()
            h_entry: Dict[str, Any] = {
                "source": feed["name"],
                "organization": feed["organization"],
                "integration_type": "RSS/Atom",
                "url": feed["url"],
                "status": "OK",
                "http_status": 200,
                "response_time_ms": 0,
                "fetched": 0,
                "zero_results": False,
                "last_checked_at": checked_at,
                "last_success_at": None,
                "error": None,
            }
            try:
                entries = self.fetch_feed_entries(feed["url"])
                h_entry["response_time_ms"] = int((time.perf_counter() - started) * 1000)
                h_entry["last_success_at"] = checked_at
            except Exception as exc:
                h_entry["response_time_ms"] = int((time.perf_counter() - started) * 1000)
                h_entry["status"] = "Failed"
                h_entry["http_status"] = None
                h_entry["error"] = str(exc)[:100]
                health_list.append(h_entry)
                continue

            count = 0
            for entry in entries:
                title = entry["title"]
                link = entry["link"]
                desc = _strip_html(entry["summary"])
                if not link.startswith("http"):
                    continue
                safe, _ = is_safe_public_url(link)
                if not safe or is_blocked_third_party(link):
                    continue
                if not is_real_opportunity_rss_item(title, desc):
                    continue
                cat = normalize_to_canonical(feed["default_category"], title, desc)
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
            h_entry["fetched"] = count
            h_entry["zero_results"] = count == 0
            health_list.append(h_entry)

        return collected, health_list

    def fetch_all(self, limit_per_feed: int = 2) -> List[Dict[str, Any]]:
        collected, _ = self.fetch_all_with_health(limit_per_feed=limit_per_feed)
        return collected

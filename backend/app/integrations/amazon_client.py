"""Official Amazon Jobs Search JSON API client for India Internships."""

import re
import time
from typing import Any, Dict, List, Tuple
from urllib.parse import urlencode

from .base_client import BaseSourceClient
from ..engine.verifier import is_blocked_third_party, is_safe_public_url

AMAZON_SEARCH_API = "https://www.amazon.jobs/en/search.json"
INTERN_TITLE_RE = re.compile(r"\b(intern|internship|internships|co-op|apprentice)\b", re.IGNORECASE)


def _strip_html(raw: str) -> str:
    return re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", raw or "")).strip()


def is_internship_title(title: str) -> bool:
    """Return True only when the job title explicitly denotes an internship."""
    return bool(INTERN_TITLE_RE.search(title or ""))


class AmazonJobsClient(BaseSourceClient):
    """Fetches verified India student internships from Amazon's public search.json API."""

    def fetch_internships(
        self,
        country: str = "IND",
        limit: int = 10,
        page_size: int = 10,
        max_pages: int = 2,
    ) -> Tuple[List[Dict[str, Any]], Dict[str, Any]]:
        results: List[Dict[str, Any]] = []
        seen_paths: set[str] = set()
        health: Dict[str, Any] = {
            "source": "Amazon Jobs Search API (India Internships)",
            "organization": "Amazon",
            "integration_type": "API",
            "status": "OK",
            "fetched": 0,
            "rejected_non_internships": 0,
            "error": None,
        }

        for page in range(max_pages):
            offset = page * page_size
            qs = urlencode(
                {
                    "base_query": "intern",
                    "country": country,
                    "result_limit": page_size,
                    "offset": offset,
                }
            )
            url = f"{AMAZON_SEARCH_API}?{qs}"
            try:
                data = self.fetch_json(url)
            except Exception as exc:
                health["status"] = "Failed" if page == 0 else "Partial"
                health["error"] = str(exc)[:100]
                break

            jobs = data.get("jobs", []) if isinstance(data, dict) else []
            if not jobs:
                break

            for job in jobs:
                if not isinstance(job, dict):
                    continue
                title = str(job.get("title") or "").strip()
                job_path = str(job.get("job_path") or "").strip()
                if not title or not job_path.startswith("/"):
                    continue

                if not is_internship_title(title):
                    health["rejected_non_internships"] += 1
                    continue

                if job_path in seen_paths:
                    continue
                seen_paths.add(job_path)

                official_url = f"https://www.amazon.jobs{job_path}"
                safe, _ = is_safe_public_url(official_url)
                if not safe or is_blocked_third_party(official_url):
                    continue

                location = str(job.get("normalized_location") or "India").strip()
                desc = _strip_html(str(job.get("description_short") or job.get("basic_qualifications") or ""))
                job_cat = str(job.get("job_category") or "Software Development").strip()
                posted = str(job.get("posted_date") or "").strip()

                results.append(
                    {
                        "title": title[:240],
                        "organization": "Amazon",
                        "company_tier": "Tier 1",
                        "category": "Internships",
                        "subcategory": job_cat[:80] or "University Internship",
                        "short_description": (desc or f"Amazon India internship: {title} ({location}).")[:340],
                        "detailed_description": (
                            f"{desc} Location: {location}."
                            + (f" Posted: {posted}." if posted else "")
                        ).strip()[:1400],
                        "duration": "Not Specified",
                        "cost_type": "Free",
                        "registration_fee": "Free",
                        "official_registration_url": official_url[:490],
                        "source_url": "https://www.amazon.jobs/en/teams/internships-for-students",
                        "location": location[:120],
                        "skills": [job_cat, "Amazon", "Internship"],
                    }
                )
                if len(results) >= limit:
                    break

            total_hits = int(data.get("hits") or 0) if isinstance(data, dict) else 0
            if len(results) >= limit or (offset + page_size) >= total_hits:
                break
            time.sleep(0.25)

        health["fetched"] = len(results)
        return results, health

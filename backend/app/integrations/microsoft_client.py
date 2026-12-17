"""Official Microsoft Learn Catalog API client."""

from typing import Any, Dict, List
import re

from .base_client import BaseSourceClient
from ..engine.verifier import is_blocked_third_party

MS_LEARN_CATALOG_API = "https://learn.microsoft.com/api/catalog/?locale=en-us&type=courses"


def _strip_html(raw: str) -> str:
    return re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", raw or "")).strip()


class MicrosoftLearnClient(BaseSourceClient):
    """Fetches official free Microsoft Learn courses via public Catalog API."""

    def fetch_courses(self, limit: int = 3) -> List[Dict[str, Any]]:
        results: List[Dict[str, Any]] = []
        try:
            data = self.fetch_json(MS_LEARN_CATALOG_API)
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
            levels = c.get("levels") or []
            results.append(
                {
                    "title": title[:240],
                    "organization": "Microsoft",
                    "company_tier": "Tier 1",
                    "category": "Company Courses",
                    "subcategory": "Official Cloud & Tech Course",
                    "short_description": (summary or title)[:340],
                    "detailed_description": (summary or title)[:1400],
                    "duration": f"{duration_hrs} hours" if duration_hrs else "Self-paced",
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

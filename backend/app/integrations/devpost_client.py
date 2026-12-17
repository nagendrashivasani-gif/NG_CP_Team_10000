"""Official Devpost Open Hackathons public API client."""

from typing import Any, Dict, List, Tuple

from .base_client import BaseSourceClient
from ..engine.verifier import is_blocked_third_party, is_safe_public_url

DEVPOST_OPEN_API = "https://devpost.com/api/hackathons?status[]=open"


class DevpostClient(BaseSourceClient):
    """Fetches open hackathons from Devpost's official public JSON API."""

    def fetch_hackathons(self, limit: int = 5) -> Tuple[List[Dict[str, Any]], Dict[str, Any]]:
        results: List[Dict[str, Any]] = []
        health: Dict[str, Any] = {
            "source": "Devpost Open Hackathons API",
            "organization": "Devpost",
            "integration_type": "API",
            "status": "OK",
            "fetched": 0,
            "error": None,
        }
        try:
            data = self.fetch_json(DEVPOST_OPEN_API)
        except Exception as exc:
            health["status"] = "Failed"
            health["error"] = str(exc)[:100]
            return results, health

        hackathons = data.get("hackathons", []) if isinstance(data, dict) else []
        for h in hackathons:
            if not isinstance(h, dict):
                continue
            title = str(h.get("title") or "").strip()
            url = str(h.get("url") or "").strip()
            if not title or not url.startswith("http"):
                continue
            safe, _ = is_safe_public_url(url)
            if not safe or is_blocked_third_party(url):
                continue

            org = str(h.get("organization_name") or "Devpost").strip()[:120]
            loc_info = h.get("displayed_location") or {}
            loc = str(loc_info.get("location") or "Online").strip() if isinstance(loc_info, dict) else "Online"
            dates = str(h.get("submission_period_dates") or "Not Specified").strip()
            themes = [str(t.get("name")) for t in (h.get("themes") or []) if isinstance(t, dict) and t.get("name")]

            results.append(
                {
                    "title": title[:240],
                    "organization": org,
                    "company_tier": "Tier 2",
                    "category": "Hackathons",
                    "subcategory": "Official Hackathon",
                    "short_description": f"Open hackathon hosted by {org} ({dates}). Location: {loc}."[:340],
                    "detailed_description": f"Official hackathon hosted by {org}. Submission window: {dates}. Mode/Location: {loc}."[:1400],
                    "duration": dates[:80],
                    "cost_type": "Free",
                    "registration_fee": "Free",
                    "official_registration_url": url[:490],
                    "source_url": "https://devpost.com/hackathons",
                    "skills": themes[:4] or ["Hackathon", "Problem Solving"],
                }
            )
            if len(results) >= limit:
                break

        health["fetched"] = len(results)
        return results, health

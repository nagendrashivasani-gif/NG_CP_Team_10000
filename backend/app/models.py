"""Row serialization helpers for Skill Orbit SQLite and PostgreSQL tables."""

import json
from typing import Any, Dict

JSON_LIST_FIELDS = {
    "domain",
    "skills_required",
    "technologies_covered",
    "eligible_branches",
    "eligible_degrees",
}


CANONICAL_TO_FRONTEND_CATEGORY: Dict[str, str] = {
    "Company Courses": "Skill Development",
    "Internships": "Internship",
    "Events": "Event",
    "Hackathons": "Hackathon",
}


def to_frontend_category(category: Any) -> str:
    cat = str(category or "")
    return CANONICAL_TO_FRONTEND_CATEGORY.get(cat, cat)


def row_to_opportunity(row: Any) -> Dict[str, Any]:
    data = dict(row)
    for field in JSON_LIST_FIELDS:
        raw = data.get(field)
        if isinstance(raw, str):
            try:
                data[field] = json.loads(raw)
            except Exception:
                data[field] = []
        elif raw is None:
            data[field] = []
    data["is_duplicate"] = bool(data.get("is_duplicate", 0))
    data["is_featured"] = bool(data.get("is_featured", 0))
    data["category"] = to_frontend_category(data.get("category"))
    data.setdefault("company_logo_url", "")
    data.setdefault("poster_url", "")
    data.setdefault("whatsapp_group_url", "")
    return data


def row_to_source(row: Any) -> Dict[str, Any]:
    data = dict(row)
    data["is_active"] = bool(data.get("is_active", 1))
    return data


def row_to_notification(row: Any) -> Dict[str, Any]:
    data = dict(row)
    data["is_read"] = bool(data.get("is_read", 0))
    return data

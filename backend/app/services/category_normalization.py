"""Four-category normalization & frontend compatibility service."""

from typing import Optional

CANONICAL_CATEGORIES = ("Company Courses", "Internships", "Events", "Hackathons")

ALIAS_TO_CANONICAL = {
    "company courses": "Company Courses",
    "skill development": "Company Courses",
    "training": "Company Courses",
    "course": "Company Courses",
    "courses": "Company Courses",
    "internships": "Internships",
    "internship": "Internships",
    "events": "Events",
    "event": "Events",
    "hackathons": "Hackathons",
    "hackathon": "Hackathons",
}


def normalize_to_canonical(
    raw_category: Optional[str] = None,
    title: str = "",
    description: str = "",
) -> str:
    """Normalize any category string or text into one of the four canonical categories."""
    if raw_category:
        mapped = ALIAS_TO_CANONICAL.get(raw_category.strip().lower())
        if mapped:
            return mapped

    text = f"{title} {description}".lower()
    if any(k in text for k in ("hackathon", "codevita", "hackwithinfy", "coding competition", "ideathon")):
        return "Hackathons"
    if any(k in text for k in ("intern", "internship", "apprentice", "fellowship", "summer training")):
        return "Internships"
    if any(k in text for k in ("workshop", "webinar", "seminar", "conference", "summit", "event")):
        return "Events"
    return "Company Courses"

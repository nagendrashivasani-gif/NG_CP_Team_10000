"""SkillOrbit backend domain services."""

from .category_normalization import CANONICAL_CATEGORIES, normalize_to_canonical
from .deduplication import is_duplicate_opportunity
from .opportunity_sync import sync_authorized_sources

__all__ = [
    "CANONICAL_CATEGORIES",
    "normalize_to_canonical",
    "is_duplicate_opportunity",
    "sync_authorized_sources",
]

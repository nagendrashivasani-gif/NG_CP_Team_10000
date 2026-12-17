"""Source authenticity and deadline verification service."""

from ..engine.verifier import (
    evaluate_deadline_status,
    is_blocked_third_party,
    match_official_source,
    verify_url_live,
)

__all__ = [
    "evaluate_deadline_status",
    "is_blocked_third_party",
    "match_official_source",
    "verify_url_live",
]

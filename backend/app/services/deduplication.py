"""Deduplication service using content hashes and normalized title+organization keys."""

from typing import Any
from ..engine.verifier import compute_content_hash


def is_duplicate_opportunity(conn: Any, title: str, organization: str, url: str) -> bool:
    c_hash = compute_content_hash(title, organization, url)
    row = conn.execute(
        "SELECT id FROM opportunities WHERE content_hash = ? OR (LOWER(title) = LOWER(?) AND LOWER(organization) = LOWER(?))",
        (c_hash, title, organization),
    ).fetchone()
    return row is not None

"""Intelligent opportunity verification and controlled auto-approval engine (Phase 23C)."""

import os
import re
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

from ..engine.verifier import (
    evaluate_deadline_status,
    extract_host,
    is_blocked_third_party,
    is_safe_public_url,
    match_official_source,
)
from .category_normalization import ALIAS_TO_CANONICAL, CANONICAL_CATEGORIES
from .deduplication import is_duplicate_opportunity

ENGINE_VERSION = "23C-1.0"

CLASSIFICATION_VERIFIED_HIGH = "VERIFIED_HIGH_CONFIDENCE"
CLASSIFICATION_NEEDS_REVIEW = "NEEDS_ADMIN_REVIEW"
CLASSIFICATION_REJECTED = "REJECTED_UNTRUSTED"
CLASSIFICATION_EXPIRED = "EXPIRED"
CLASSIFICATION_DUPLICATE = "DUPLICATE"

DISALLOWED_CATEGORIES = {"career", "careers", "job", "jobs", "placement", "placements", "roadmap", "ai recommendation"}


def is_auto_approval_enabled() -> bool:
    """Auto-approval is disabled (False) by default unless explicitly enabled via env."""
    return os.getenv("SKILL_ORBIT_AUTO_APPROVAL_ENABLED", "false").strip().lower() == "true"


def get_thresholds() -> Dict[str, int]:
    return {
        "high_confidence": int(os.getenv("SKILL_ORBIT_VERIFICATION_HIGH_THRESHOLD", "90")),
        "review": int(os.getenv("SKILL_ORBIT_VERIFICATION_REVIEW_THRESHOLD", "60")),
    }


def _check_org_url_alignment(organization: str, host: str, matched_source_org: Optional[str]) -> bool:
    """Detect obvious organization spoofing (e.g., claiming Google on an unrelated domain)."""
    org_clean = re.sub(r"[^a-z0-9]", "", (organization or "").lower())
    if not org_clean or not host:
        return False
    if matched_source_org:
        src_clean = re.sub(r"[^a-z0-9]", "", matched_source_org.lower())
        if src_clean and (org_clean in src_clean or src_clean in org_clean):
            return True
    # Direct brand-in-domain check for major organizations
    brand_tokens = [t for t in re.split(r"\s+", (organization or "").lower()) if len(t) >= 3 and t not in {"india", "corp", "inc", "ltd", "official", "the"}]
    if any(tok in host for tok in brand_tokens):
        return True
    # Government / academic suffix is valid for government/ministry entities
    if host.endswith((".gov.in", ".nic.in", ".ac.in", ".edu.in", ".res.in")):
        return True
    return matched_source_org is not None


def can_modify_existing_opportunity(existing_row: Optional[Dict[str, Any]]) -> bool:
    """Existing Approved records must never be overwritten or downgraded by automation."""
    if not existing_row:
        return True
    return existing_row.get("approval_status") != "Approved"


def evaluate_opportunity_candidate(
    candidate: Dict[str, Any],
    conn: Any,
    *,
    dry_run: bool = True,
    authorized_client: bool = False,
) -> Dict[str, Any]:
    """Evaluate a candidate opportunity using official source evidence and mandatory checks."""
    thresholds = get_thresholds()
    title = (candidate.get("title") or "").strip()
    organization = (candidate.get("organization") or "").strip()
    raw_category = (candidate.get("category") or "").strip()
    reg_url = (candidate.get("official_registration_url") or "").strip()
    source_url = (candidate.get("source_url") or reg_url).strip()
    description = (candidate.get("short_description") or candidate.get("detailed_description") or "").strip()
    deadline = (candidate.get("application_deadline") or "Not Specified").strip()

    score = 0
    evidence: List[str] = []
    failed_checks: List[str] = []
    warnings: List[str] = []

    # 1. Registration URL presence & SSRF/URL safety (mandatory)
    has_reg_url = bool(reg_url)
    if not has_reg_url:
        failed_checks.append("missing_registration_url")
    else:
        url_safe, url_reason = is_safe_public_url(reg_url)
        if not url_safe:
            failed_checks.append(f"unsafe_url:{url_reason}")
        elif is_blocked_third_party(reg_url):
            failed_checks.append("blocked_third_party_domain")
        else:
            score += 20
            evidence.append(f"Safe official URL validated ({extract_host(reg_url)})")

    if source_url and source_url != reg_url:
        src_safe, _ = is_safe_public_url(source_url)
        if not src_safe or is_blocked_third_party(source_url):
            failed_checks.append("unsafe_or_third_party_source_url")

    # 2. Official source registry authenticity & trust tier (mandatory for auto-approval)
    target_check_url = reg_url or source_url
    is_official, matched_name, matched_tier = (
        match_official_source(target_check_url, conn) if target_check_url else (False, None, None)
    )
    if not is_official and source_url and source_url != target_check_url:
        is_official, matched_name, matched_tier = match_official_source(source_url, conn)

    source_trust_tier = matched_tier or "Untrusted"
    if is_official:
        score += 30
        evidence.append(f"Verified official source: {matched_name} ({source_trust_tier})")
    elif authorized_client:
        warnings.append("Authorized integration source not matched in local source_registry")
    else:
        failed_checks.append("untrusted_or_unregistered_source")

    # 3. Organization identity & anti-spoofing alignment
    host = extract_host(reg_url) if reg_url else extract_host(source_url)
    matched_org = None
    if is_official and host:
        row = conn.execute(
            "SELECT organization FROM source_registry WHERE is_active = 1 AND LOWER(official_domain) = LOWER(?)",
            (host,),
        ).fetchone()
        if row:
            matched_org = row["organization"]

    if not organization:
        failed_checks.append("missing_organization")
    elif not _check_org_url_alignment(organization, host, matched_org) and not authorized_client:
        failed_checks.append("organization_url_mismatch")
    else:
        score += 15
        evidence.append(f"Organization '{organization}' aligned with host '{host}'")

    # 4. Category relevance (strictly 4 canonical categories)
    cat_lower = raw_category.lower()
    if cat_lower in DISALLOWED_CATEGORIES:
        failed_checks.append(f"disallowed_category:{raw_category}")
        canonical_category = raw_category
    else:
        canonical_category = ALIAS_TO_CANONICAL.get(cat_lower, "")
        if canonical_category in CANONICAL_CATEGORIES:
            score += 15
            evidence.append(f"Canonical category verified: {canonical_category}")
        else:
            failed_checks.append(f"invalid_category:{raw_category or 'missing'}")

    # 5. Title & description quality
    if len(title) >= 8:
        score += 5
        evidence.append("Title length & structure valid")
    else:
        failed_checks.append("insufficient_title_quality")

    if len(description) >= 20:
        score += 5
        evidence.append("Supporting description present")
    else:
        warnings.append("Short or missing description")

    # 6. Deadline & expiry check
    is_expired = False
    if deadline and deadline != "Not Specified":
        status_eval = evaluate_deadline_status(deadline, "Open")
        if status_eval == "Closed":
            is_expired = True
            failed_checks.append(f"expired_deadline:{deadline}")
        else:
            score += 10
            evidence.append(f"Valid active deadline: {deadline} ({status_eval})")
    else:
        warnings.append("Application deadline not specified")

    # 7. Duplicate detection
    is_duplicate = False
    if title and organization and reg_url:
        is_duplicate = is_duplicate_opportunity(conn, title, organization, reg_url)
        if is_duplicate:
            failed_checks.append("duplicate_opportunity")

    # 8. Classification (mandatory failures always override numerical score)
    if is_duplicate:
        classification = CLASSIFICATION_DUPLICATE
    elif is_expired:
        classification = CLASSIFICATION_EXPIRED
    elif any(
        f.startswith(("unsafe_url", "blocked_third_party", "untrusted_or_unregistered", "organization_url_mismatch", "disallowed_category", "invalid_category", "missing_registration_url", "unsafe_or_third_party"))
        for f in failed_checks
    ):
        classification = CLASSIFICATION_REJECTED
    elif score >= thresholds["high_confidence"] and len(failed_checks) == 0 and len(warnings) == 0:
        classification = CLASSIFICATION_VERIFIED_HIGH
    elif score >= thresholds["review"]:
        classification = CLASSIFICATION_NEEDS_REVIEW
    else:
        classification = CLASSIFICATION_NEEDS_REVIEW if (is_official or authorized_client) else CLASSIFICATION_REJECTED

    # 9. Controlled auto-approval eligibility
    auto_eligible = (
        classification == CLASSIFICATION_VERIFIED_HIGH
        and score >= thresholds["high_confidence"]
        and len(failed_checks) == 0
        and is_official
        and has_reg_url
        and not is_expired
        and not is_duplicate
        and canonical_category in CANONICAL_CATEGORIES
    )

    if auto_eligible:
        recommendation = "Auto-Approval Eligible (Dry-Run)" if (dry_run or not is_auto_approval_enabled()) else "Auto-Approve"
        reason = "All mandatory verification checks passed with high confidence."
    elif classification == CLASSIFICATION_NEEDS_REVIEW:
        recommendation = "Queue for Admin Review"
        reason = "; ".join(warnings or failed_checks) or "Requires human verification of incomplete details."
    elif classification == CLASSIFICATION_DUPLICATE:
        recommendation = "Skip Duplicate"
        reason = "Opportunity already exists in SkillOrbit."
    elif classification == CLASSIFICATION_EXPIRED:
        recommendation = "Reject Expired"
        reason = f"Opportunity deadline ({deadline}) has already passed."
    else:
        recommendation = "Reject / Quarantine"
        reason = "; ".join(failed_checks) or "Failed mandatory source authenticity or safety checks."

    return {
        "title": title,
        "organization": organization,
        "category": canonical_category or raw_category,
        "official_registration_url": reg_url,
        "verification_score": min(100, max(0, score)),
        "source_trust_tier": source_trust_tier,
        "classification": classification,
        "evidence": evidence,
        "failed_checks": failed_checks,
        "warnings": warnings,
        "auto_approval_eligible": auto_eligible,
        "auto_approval_enabled": is_auto_approval_enabled(),
        "dry_run": dry_run,
        "recommendation": recommendation,
        "reason": reason,
        "engine_version": ENGINE_VERSION,
        "evaluated_at": datetime.now(timezone.utc).isoformat(),
    }

"""Admin Control Center routes: Overview, Student Management, and Notification Center (Phases 23J-23M)."""

import json
from typing import Any, Dict, List, Optional
from fastapi import APIRouter, Depends, HTTPException, Query

from .auth import require_admin_if_strict
from .database import check_db_health, get_db
from .services.email_service import validate_smtp_config

router = APIRouter(prefix="/api/admin", tags=["admin"])

_ALERT_CATEGORY_MAP: Dict[str, tuple[str, str]] = {
    "student_registration": ("Student Registration", "info"),
    "new_discovery": ("Opportunity Management", "info"),
    "opportunity_approved": ("Opportunity Management", "info"),
    "opportunity_rejected": ("Opportunity Management", "warning"),
    "closing_soon": ("Opportunity Management", "warning"),
    "sync_failure": ("Source Monitoring", "critical"),
    "source_monitoring": ("Source Monitoring", "warning"),
    "verification_engine": ("Verification Engine", "warning"),
    "email_system": ("Email System", "critical"),
    "security": ("Security", "critical"),
}


def _classify_notification(alert_type: str) -> tuple[str, str]:
    key = (alert_type or "").strip().lower()
    if key in _ALERT_CATEGORY_MAP:
        return _ALERT_CATEGORY_MAP[key]
    if "student" in key or "signup" in key:
        return ("Student Registration", "info")
    if "sync" in key or "source" in key:
        return ("Source Monitoring", "warning")
    if "verify" in key or "suspicious" in key:
        return ("Verification Engine", "warning")
    if "smtp" in key or "email" in key or "otp" in key:
        return ("Email System", "critical")
    if "security" in key or "unauth" in key:
        return ("Security", "critical")
    return ("Opportunity Management", "info")


def _safe_student_row(r: Any) -> Dict[str, Any]:
    return {
        "id": r["id"],
        "full_name": r["full_name"],
        "email": r["email"],
        "mobile": r["mobile"] or "Not provided",
        "college_name": (r["college_name"] or "").strip() or "Not provided",
        "course_branch": "Not provided",
        "year_of_study": "Not provided",
        "role": r["role"],
        "account_status": "Verified",
        "notifications_enabled": bool(r["notifications_enabled"]),
        "created_at": r["created_at"],
    }


@router.get("/overview")
def admin_overview(
    _admin: Optional[dict] = Depends(require_admin_if_strict),
    conn: Any = Depends(get_db),
):
    """Real-time Control Center overview statistics from Supabase/SQLite."""
    total_students = conn.execute(
        "SELECT COUNT(*) AS cnt FROM users WHERE role = 'student'"
    ).fetchone()["cnt"]
    total_opps = conn.execute("SELECT COUNT(*) AS cnt FROM opportunities").fetchone()["cnt"]
    approved_opps = conn.execute(
        "SELECT COUNT(*) AS cnt FROM opportunities WHERE approval_status = 'Approved'"
    ).fetchone()["cnt"]
    pending_opps = conn.execute(
        "SELECT COUNT(*) AS cnt FROM opportunities WHERE approval_status = 'Pending'"
    ).fetchone()["cnt"]
    rejected_opps = conn.execute(
        "SELECT COUNT(*) AS cnt FROM opportunities WHERE approval_status = 'Rejected'"
    ).fetchone()["cnt"]
    total_regs = conn.execute("SELECT COUNT(*) AS cnt FROM registrations").fetchone()["cnt"]
    active_sources = conn.execute(
        "SELECT COUNT(*) AS cnt FROM source_registry WHERE is_active = 1"
    ).fetchone()["cnt"]
    failed_sources = conn.execute(
        "SELECT COUNT(*) AS cnt FROM source_registry WHERE is_active = 1 AND LOWER(last_status) LIKE '%fail%'"
    ).fetchone()["cnt"]
    unread_admin_notifs = conn.execute(
        "SELECT COUNT(*) AS cnt FROM notifications WHERE audience = 'admin' AND is_read = 0"
    ).fetchone()["cnt"]

    db_health = check_db_health()
    smtp_status = validate_smtp_config()

    return {
        "total_students": total_students,
        "verified_students": total_students,
        "total_opportunities": total_opps,
        "approved_opportunities": approved_opps,
        "pending_opportunities": pending_opps,
        "rejected_opportunities": rejected_opps,
        "total_registrations": total_regs,
        "active_sources": active_sources,
        "failed_sources": failed_sources,
        "unread_admin_notifications": unread_admin_notifs,
        "system_health": {
            "backend": "ok",
            "database_provider": db_health.get("provider"),
            "database_connected": bool(db_health.get("connected")),
            "scheduler": "APScheduler (6h sync / 24h expiry, single-worker)",
            "smtp_configured": bool(smtp_status.get("configured")),
        },
    }


@router.get("/students")
def list_students(
    q: str = Query(default="", max_length=120),
    date_from: str = Query(default="", max_length=20),
    date_to: str = Query(default="", max_length=20),
    page: int = Query(default=1, ge=1, le=500),
    page_size: int = Query(default=15, ge=1, le=100),
    _admin: Optional[dict] = Depends(require_admin_if_strict),
    conn: Any = Depends(get_db),
):
    """List verified student accounts with search, date filtering, and pagination."""
    clauses = ["role = 'student'"]
    params: List[Any] = []

    if q.strip():
        like = f"%{q.strip()}%"
        clauses.append("(LOWER(full_name) LIKE LOWER(?) OR LOWER(email) LIKE LOWER(?))")
        params.extend([like, like])
    if date_from.strip():
        clauses.append("SUBSTR(created_at, 1, 10) >= ?")
        params.append(date_from.strip()[:10])
    if date_to.strip():
        clauses.append("SUBSTR(created_at, 1, 10) <= ?")
        params.append(date_to.strip()[:10])

    where_sql = " AND ".join(clauses)
    total = conn.execute(
        f"SELECT COUNT(*) AS cnt FROM users WHERE {where_sql}",
        tuple(params),
    ).fetchone()["cnt"]

    offset = (page - 1) * page_size
    rows = conn.execute(
        f"SELECT id, full_name, mobile, email, college_name, role, notifications_enabled, created_at "
        f"FROM users WHERE {where_sql} ORDER BY id DESC LIMIT ? OFFSET ?",
        tuple(params + [page_size, offset]),
    ).fetchall()

    items = []
    for r in rows:
        reg_cnt = conn.execute(
            "SELECT COUNT(*) AS cnt FROM registrations WHERE user_id = ?", (r["id"],)
        ).fetchone()["cnt"]
        saved_cnt = conn.execute(
            "SELECT COUNT(*) AS cnt FROM saved_opportunities WHERE user_id = ?", (r["id"],)
        ).fetchone()["cnt"]
        items.append(
            {
                **_safe_student_row(r),
                "registration_count": reg_cnt,
                "saved_count": saved_cnt,
            }
        )

    return {"items": items, "total": total, "page": page, "page_size": page_size}


@router.get("/students/{student_id}")
def get_student_detail(
    student_id: int,
    _admin: Optional[dict] = Depends(require_admin_if_strict),
    conn: Any = Depends(get_db),
):
    row = conn.execute(
        "SELECT id, full_name, mobile, email, college_name, bio, role, notifications_enabled, created_at "
        "FROM users WHERE id = ? AND role = 'student'",
        (student_id,),
    ).fetchone()
    if not row:
        raise HTTPException(status_code=404, detail="Student not found.")

    reg_cnt = conn.execute(
        "SELECT COUNT(*) AS cnt FROM registrations WHERE user_id = ?", (student_id,)
    ).fetchone()["cnt"]
    saved_cnt = conn.execute(
        "SELECT COUNT(*) AS cnt FROM saved_opportunities WHERE user_id = ?", (student_id,)
    ).fetchone()["cnt"]
    ach_cnt = conn.execute(
        "SELECT COUNT(*) AS cnt FROM achievements WHERE user_id = ?", (student_id,)
    ).fetchone()["cnt"]

    return {
        **_safe_student_row(row),
        "bio": (row["bio"] or "").strip() or "Not provided",
        "registration_count": reg_cnt,
        "saved_count": saved_cnt,
        "achievement_count": ach_cnt,
    }


@router.get("/students/{student_id}/registrations")
def get_student_registrations(
    student_id: int,
    _admin: Optional[dict] = Depends(require_admin_if_strict),
    conn: Any = Depends(get_db),
):
    exists = conn.execute(
        "SELECT id FROM users WHERE id = ? AND role = 'student'", (student_id,)
    ).fetchone()
    if not exists:
        raise HTTPException(status_code=404, detail="Student not found.")

    rows = conn.execute(
        """
        SELECT r.id, r.opportunity_id, r.status, r.created_at,
               o.title AS opportunity_title, o.organization, o.category
        FROM registrations r
        LEFT JOIN opportunities o ON o.opportunity_id = r.opportunity_id
        WHERE r.user_id = ?
        ORDER BY r.id DESC
        """,
        (student_id,),
    ).fetchall()
    return [dict(r) for r in rows]


@router.get("/students/{student_id}/achievements")
def get_student_achievements(
    student_id: int,
    _admin: Optional[dict] = Depends(require_admin_if_strict),
    conn: Any = Depends(get_db),
):
    exists = conn.execute(
        "SELECT id FROM users WHERE id = ? AND role = 'student'", (student_id,)
    ).fetchone()
    if not exists:
        raise HTTPException(status_code=404, detail="Student not found.")

    rows = conn.execute(
        "SELECT id, title, organization, description, achievement_date, skills, created_at "
        "FROM achievements WHERE user_id = ? ORDER BY id DESC",
        (student_id,),
    ).fetchall()
    items = []
    for r in rows:
        d = dict(r)
        try:
            d["skills"] = json.loads(d.get("skills") or "[]")
        except Exception:
            d["skills"] = []
        items.append(d)
    return items


@router.get("/notifications")
def list_admin_notifications(
    category: str = Query(default="All", max_length=60),
    unread_only: bool = Query(default=False),
    page: int = Query(default=1, ge=1, le=500),
    page_size: int = Query(default=20, ge=1, le=100),
    _admin: Optional[dict] = Depends(require_admin_if_strict),
    conn: Any = Depends(get_db),
):
    """Central Admin Notification Center with category classification, unread count, and pagination."""
    sql = "SELECT * FROM notifications WHERE audience = 'admin'"
    params: List[Any] = []
    if unread_only:
        sql += " AND is_read = 0"
    sql += " ORDER BY id DESC"

    rows = conn.execute(sql, tuple(params)).fetchall()
    enriched = []
    unread_count = 0
    for r in rows:
        is_read = bool(r["is_read"])
        if not is_read:
            unread_count += 1
        cat_name, severity = _classify_notification(r["alert_type"])
        if category != "All" and cat_name.lower() != category.strip().lower():
            continue
        enriched.append(
            {
                "id": r["id"],
                "audience": r["audience"],
                "alert_type": r["alert_type"],
                "category": cat_name,
                "severity": severity,
                "title": r["title"],
                "message": r["message"],
                "opportunity_id": r["opportunity_id"],
                "is_read": is_read,
                "created_at": r["created_at"],
            }
        )

    total = len(enriched)
    start = (page - 1) * page_size
    return {
        "items": enriched[start : start + page_size],
        "total": total,
        "unread_count": unread_count,
        "page": page,
        "page_size": page_size,
    }


@router.post("/notifications/read-all")
def mark_all_admin_notifications_read(
    _admin: Optional[dict] = Depends(require_admin_if_strict),
    conn: Any = Depends(get_db),
):
    conn.execute("UPDATE notifications SET is_read = 1 WHERE audience = 'admin' AND is_read = 0")
    conn.commit()
    return {"ok": True}

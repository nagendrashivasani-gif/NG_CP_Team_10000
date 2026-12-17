from contextlib import asynccontextmanager
import csv
from datetime import date, datetime, timezone
import io
import json
import os
from typing import Any, Dict, List, Optional

from apscheduler.schedulers.background import BackgroundScheduler
from fastapi import Depends, FastAPI, Header, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse, StreamingResponse

from .auth import get_current_user, require_admin_if_strict
from .database import check_db_health, close_pool, db_session, get_db, init_db, is_postgres
from .engine.crawler import run_discovery_cycle
from .engine.feeds_and_apis import sync_official_feeds_and_apis
from .engine.search_discovery import ingest_search_discoveries, search_official_opportunities
from .engine.verifier import (
    compute_content_hash,
    evaluate_deadline_status,
    is_blocked_third_party,
    match_official_source,
    verify_url_live,
)
from .models import row_to_notification, row_to_opportunity, row_to_source, to_frontend_category
from .routes_admin import router as admin_router
from .routes_student import router as student_router
from .scheduler import configure_scheduler
from .services.email_service import notify_opportunity_approved
from .schemas import (
    AdminDecision,
    DashboardStats,
    DiscoveryRunOut,
    NotificationOut,
    OpportunityCreate,
    OpportunityOut,
    SourceOut,
    UrlVerifyRequest,
    UrlVerifyResponse,
)
from .seed import seed_database

scheduler = BackgroundScheduler()


def scheduled_daily_discovery():
    with db_session() as conn:
        run_discovery_cycle(
            conn,
            crawl_live=True,
            max_sources=8,
            use_search_engine=True,
            use_feeds_and_apis=True,
        )


@asynccontextmanager
async def lifespan(app: FastAPI):
    if is_postgres():
        # Read-only connectivity verification on startup (does not mutate production Supabase)
        check_db_health()
    else:
        init_db()
        with db_session() as conn:
            seed_database(conn)

    if not scheduler.running:
        configure_scheduler(scheduler)
        scheduler.start()
    yield
    if scheduler.running:
        scheduler.shutdown(wait=False)
    close_pool()


app = FastAPI(
    title="Skill Orbit Opportunity Discovery API",
    description="Centralized platform to discover, verify, classify, and serve student opportunities from official company & government portals.",
    version="1.0.0",
    lifespan=lifespan,
)

cors_origins = [
    origin.strip()
    for origin in os.getenv("CORS_ORIGINS", "http://localhost:3000,http://127.0.0.1:3000").split(",")
    if origin.strip()
]

app.add_middleware(
    CORSMiddleware,
    allow_origins=cors_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.middleware("http")
async def add_security_headers(request, call_next):
    response = await call_next(request)
    response.headers.setdefault("X-Content-Type-Options", "nosniff")
    response.headers.setdefault("X-Frame-Options", "DENY")
    response.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
    return response

app.include_router(student_router)
app.include_router(admin_router)


@app.get("/api/health")
def health_check():
    db_status = check_db_health()
    return {
        "status": "ok" if db_status.get("connected") else "degraded",
        "service": "skill-orbit-api",
        "database": db_status,
    }


@app.get("/api/stats", response_model=DashboardStats)
def get_stats(conn: sqlite3.Connection = Depends(get_db)):
    all_opps = conn.execute("SELECT category, company_tier, cost_type, approval_status, status FROM opportunities").fetchall()
    total_sources = conn.execute("SELECT COUNT(*) AS cnt FROM source_registry").fetchone()["cnt"]

    by_category: dict[str, int] = {}
    by_tier: dict[str, int] = {}
    by_cost: dict[str, int] = {}
    approved_open = 0
    pending_approval = 0
    closing_soon = 0

    for opp in all_opps:
        cat_label = to_frontend_category(opp["category"])
        by_category[cat_label] = by_category.get(cat_label, 0) + 1
        by_tier[opp["company_tier"]] = by_tier.get(opp["company_tier"], 0) + 1
        by_cost[opp["cost_type"]] = by_cost.get(opp["cost_type"], 0) + 1
        if opp["approval_status"] == "Approved" and opp["status"] in ("Open", "Closing Soon", "Upcoming", "Ongoing"):
            approved_open += 1
        if opp["approval_status"] == "Pending":
            pending_approval += 1
        if opp["status"] == "Closing Soon":
            closing_soon += 1

    return DashboardStats(
        total_opportunities=len(all_opps),
        approved_open=approved_open,
        pending_approval=pending_approval,
        closing_soon=closing_soon,
        total_sources=total_sources,
        by_category=by_category,
        by_tier=by_tier,
        by_cost=by_cost,
    )


CATEGORY_EQUIVALENTS: Dict[str, List[str]] = {
    "company courses": ["Company Courses", "Skill Development", "Training", "Course", "Courses"],
    "skill development": ["Company Courses", "Skill Development", "Training", "Course", "Courses"],
    "training": ["Company Courses", "Skill Development", "Training", "Course", "Courses"],
    "course": ["Company Courses", "Skill Development", "Training", "Course", "Courses"],
    "courses": ["Company Courses", "Skill Development", "Training", "Course", "Courses"],
    "internships": ["Internships", "Internship"],
    "internship": ["Internships", "Internship"],
    "events": ["Events", "Event"],
    "event": ["Events", "Event"],
    "hackathons": ["Hackathons", "Hackathon"],
    "hackathon": ["Hackathons", "Hackathon"],
}


def _expand_category_filter(category: str) -> List[str]:
    return CATEGORY_EQUIVALENTS.get(category.strip().lower(), [category])


def _filter_opportunities(
    conn: sqlite3.Connection,
    search: Optional[str] = None,
    organization: Optional[str] = None,
    category: Optional[str] = None,
    company_tier: Optional[str] = None,
    domain: Optional[str] = None,
    academic_year: Optional[str] = None,
    qualification: Optional[str] = None,
    branch: Optional[str] = None,
    cost_type: Optional[str] = None,
    mode: Optional[str] = None,
    location: Optional[str] = None,
    status: Optional[str] = None,
    certificate_available: Optional[str] = None,
    stipend_only: Optional[bool] = None,
    closing_soon: Optional[bool] = None,
    featured_only: Optional[bool] = None,
    approval_status: Optional[str] = "Approved",
    include_closed: bool = False,
) -> List[Dict[str, Any]]:
    clauses: List[str] = []
    params: List[Any] = []

    if approval_status and approval_status != "All":
        clauses.append("approval_status = ?")
        params.append(approval_status)
    if featured_only:
        clauses.append("is_featured = 1")
    if organization:
        clauses.append("LOWER(organization) LIKE ?")
        params.append(f"%{organization.lower()}%")
    if category and category != "All":
        cat_values = _expand_category_filter(category)
        placeholders = ", ".join(["?"] * len(cat_values))
        clauses.append(f"category IN ({placeholders})")
        params.extend(cat_values)
    if company_tier and company_tier != "All":
        clauses.append("company_tier = ?")
        params.append(company_tier)
    if cost_type and cost_type != "All":
        clauses.append("cost_type = ?")
        params.append(cost_type)
    if mode and mode != "All":
        clauses.append("mode = ?")
        params.append(mode)
    if location:
        clauses.append("LOWER(location) LIKE ?")
        params.append(f"%{location.lower()}%")
    if status and status != "All":
        clauses.append("status = ?")
        params.append(status)
    elif not include_closed and approval_status != "All":
        clauses.append("status != 'Closed'")
    if closing_soon:
        clauses.append("status = 'Closing Soon'")
    if certificate_available and certificate_available != "All":
        clauses.append("certificate_available = ?")
        params.append(certificate_available)

    where_sql = f"WHERE {' AND '.join(clauses)}" if clauses else ""
    rows = conn.execute(f"SELECT * FROM opportunities {where_sql} ORDER BY id DESC", params).fetchall()

    filtered: List[Dict[str, Any]] = []
    seen_keys = set()
    for r in rows:
        opp = row_to_opportunity(r)
        if not include_closed and status != "Closed" and approval_status != "All":
            if evaluate_deadline_status(opp.get("application_deadline", ""), opp.get("status", "")) == "Closed":
                continue
        dedup_key = (opp["title"].strip().lower(), opp["organization"].strip().lower())
        if dedup_key in seen_keys:
            continue
        seen_keys.add(dedup_key)
        if search:
            q = search.lower()
            haystack = " ".join(
                [
                    opp["title"],
                    opp["organization"],
                    opp["short_description"],
                    opp["category"],
                    " ".join(opp["domain"]),
                    " ".join(opp["technologies_covered"]),
                ]
            ).lower()
            if q not in haystack:
                continue
        if domain and domain != "All":
            if not any(domain.lower() in d.lower() for d in opp["domain"]):
                continue
        if branch and branch != "All":
            branches_str = " ".join(opp["eligible_branches"]).lower()
            if "all" not in branches_str and branch.lower() not in branches_str:
                continue
        if academic_year and academic_year != "All":
            ay = opp["eligible_academic_years"].lower()
            if "all" not in ay and academic_year.lower() not in ay:
                continue
        if qualification and qualification != "All":
            if qualification.lower() not in opp["eligible_qualifications"].lower():
                continue
        if stipend_only:
            s = opp["stipend_or_prize"].lower()
            if s in ("not specified", "not applicable", "none", ""):
                continue
        filtered.append(opp)

    return filtered


VALID_APPROVAL_STATUSES = {"Approved", "Pending", "Rejected", "All"}


@app.get("/api/opportunities", response_model=List[OpportunityOut])
def list_opportunities(
    search: Optional[str] = None,
    organization: Optional[str] = None,
    category: Optional[str] = None,
    company_tier: Optional[str] = None,
    domain: Optional[str] = None,
    academic_year: Optional[str] = None,
    qualification: Optional[str] = None,
    branch: Optional[str] = None,
    cost_type: Optional[str] = None,
    mode: Optional[str] = None,
    location: Optional[str] = None,
    status: Optional[str] = None,
    certificate_available: Optional[str] = None,
    stipend_only: Optional[bool] = None,
    closing_soon: Optional[bool] = None,
    featured_only: Optional[bool] = None,
    include_closed: bool = False,
    limit: Optional[int] = Query(None, ge=1, le=200),
    offset: int = Query(0, ge=0),
    approval_status: Optional[str] = Query("Approved"),
    authorization: Optional[str] = Header(default=None),
    conn: Any = Depends(get_db),
):
    if approval_status not in VALID_APPROVAL_STATUSES:
        raise HTTPException(status_code=400, detail="Invalid approval_status filter.")
    if approval_status != "Approved":
        require_admin_if_strict(authorization=authorization, conn=conn)
    items = _filter_opportunities(
        conn=conn,
        search=search,
        organization=organization,
        category=category,
        company_tier=company_tier,
        domain=domain,
        academic_year=academic_year,
        qualification=qualification,
        branch=branch,
        cost_type=cost_type,
        mode=mode,
        location=location,
        status=status,
        certificate_available=certificate_available,
        stipend_only=stipend_only,
        closing_soon=closing_soon,
        featured_only=featured_only,
        approval_status=approval_status,
        include_closed=include_closed,
    )
    if limit is not None:
        return items[offset : offset + limit]
    return items[offset:]


@app.get("/api/opportunities/{opportunity_id}", response_model=OpportunityOut)
def get_opportunity(opportunity_id: str, conn: sqlite3.Connection = Depends(get_db)):
    row = conn.execute(
        "SELECT * FROM opportunities WHERE opportunity_id = ?", (opportunity_id,)
    ).fetchone()
    if not row:
        raise HTTPException(status_code=404, detail="Opportunity not found")
    return row_to_opportunity(row)


@app.post("/api/opportunities", response_model=OpportunityOut, status_code=201)
def create_opportunity(
    payload: OpportunityCreate,
    _admin: Optional[dict] = Depends(require_admin_if_strict),
    conn: sqlite3.Connection = Depends(get_db),
):
    if is_blocked_third_party(payload.source_url) or is_blocked_third_party(payload.official_registration_url):
        raise HTTPException(
            status_code=400,
            detail="Unofficial blogs, social media links, or third-party job portals are not allowed as primary sources.",
        )

    c_hash = compute_content_hash(payload.title, payload.organization, payload.official_registration_url)
    existing = conn.execute(
        "SELECT opportunity_id FROM opportunities WHERE content_hash = ?", (c_hash,)
    ).fetchone()
    if existing:
        raise HTTPException(
            status_code=409,
            detail=f"Duplicate opportunity detected (matches {existing['opportunity_id']}).",
        )

    is_official, matched_source, _ = match_official_source(payload.source_url, conn)
    today_str = date.today().isoformat()
    now_iso = datetime.now(timezone.utc).isoformat()
    total = conn.execute("SELECT COUNT(*) AS cnt FROM opportunities").fetchone()["cnt"]
    opp_id = f"SKO-{total + 1:04d}"

    data = payload.model_dump()
    data["opportunity_id"] = opp_id
    data["verification_date"] = data["verification_date"] or today_str
    data["status"] = evaluate_deadline_status(data["application_deadline"], data["status"])
    data["approval_status"] = payload.approval_status or "Pending"
    data["verification_status"] = "Official source verified" if is_official else "Pending Verification"
    data["content_hash"] = c_hash
    data["is_duplicate"] = 0
    data["created_at"] = now_iso
    data["updated_at"] = now_iso

    for list_col in ("domain", "skills_required", "technologies_covered", "eligible_branches", "eligible_degrees"):
        data[list_col] = json.dumps(data.get(list_col, []))

    cols = ", ".join(data.keys())
    placeholders = ", ".join(["?"] * len(data))
    conn.execute(f"INSERT INTO opportunities ({cols}) VALUES ({placeholders})", list(data.values()))

    conn.execute(
        """
        INSERT INTO notifications (audience, alert_type, title, message, opportunity_id, is_read, created_at)
        VALUES (?, ?, ?, ?, ?, 0, ?)
        """,
        (
            "admin",
            "new_discovery",
            f"New Opportunity Added: {payload.title}",
            f"Submitted for {payload.organization} ({data['approval_status']}). Source match: {matched_source or 'Manual review required'}.",
            opp_id,
            now_iso,
        ),
    )
    conn.commit()
    row = conn.execute("SELECT * FROM opportunities WHERE opportunity_id = ?", (opp_id,)).fetchone()
    return row_to_opportunity(row)


@app.post("/api/opportunities/{opportunity_id}/approve", response_model=OpportunityOut)
def approve_opportunity(
    opportunity_id: str,
    decision: AdminDecision,
    _admin: Optional[dict] = Depends(require_admin_if_strict),
    conn: sqlite3.Connection = Depends(get_db),
):
    row = conn.execute("SELECT * FROM opportunities WHERE opportunity_id = ?", (opportunity_id,)).fetchone()
    if not row:
        raise HTTPException(status_code=404, detail="Opportunity not found")
    today_str = date.today().isoformat()
    now_iso = datetime.now(timezone.utc).isoformat()
    notes = decision.admin_notes or row["admin_notes"]
    conn.execute(
        """
        UPDATE opportunities
        SET approval_status = 'Approved', verification_status = 'Official source verified',
            admin_notes = ?, last_updated_date = ?, updated_at = ?
        WHERE opportunity_id = ?
        """,
        (notes, today_str, now_iso, opportunity_id),
    )
    conn.commit()
    updated = conn.execute("SELECT * FROM opportunities WHERE opportunity_id = ?", (opportunity_id,)).fetchone()
    notify_opportunity_approved(conn, updated)
    return row_to_opportunity(updated)


@app.post("/api/opportunities/{opportunity_id}/reject", response_model=OpportunityOut)
def reject_opportunity(
    opportunity_id: str,
    decision: AdminDecision,
    _admin: Optional[dict] = Depends(require_admin_if_strict),
    conn: sqlite3.Connection = Depends(get_db),
):
    row = conn.execute("SELECT * FROM opportunities WHERE opportunity_id = ?", (opportunity_id,)).fetchone()
    if not row:
        raise HTTPException(status_code=404, detail="Opportunity not found")
    today_str = date.today().isoformat()
    now_iso = datetime.now(timezone.utc).isoformat()
    notes = decision.admin_notes or row["admin_notes"]
    conn.execute(
        """
        UPDATE opportunities
        SET approval_status = 'Rejected', admin_notes = ?, last_updated_date = ?, updated_at = ?
        WHERE opportunity_id = ?
        """,
        (notes, today_str, now_iso, opportunity_id),
    )
    conn.commit()
    updated = conn.execute("SELECT * FROM opportunities WHERE opportunity_id = ?", (opportunity_id,)).fetchone()
    return row_to_opportunity(updated)


@app.post("/api/opportunities/verify-url", response_model=UrlVerifyResponse)
def verify_url(
    req: UrlVerifyRequest,
    _admin: Optional[dict] = Depends(require_admin_if_strict),
    conn: sqlite3.Connection = Depends(get_db),
):
    return verify_url_live(req.url, conn)


@app.get("/api/export/json")
def export_json(
    approval_status: str = "Approved",
    category: Optional[str] = None,
    authorization: Optional[str] = Header(default=None),
    conn: sqlite3.Connection = Depends(get_db),
):
    if approval_status not in VALID_APPROVAL_STATUSES:
        raise HTTPException(status_code=400, detail="Invalid approval_status for export.")
    if approval_status != "Approved":
        require_admin_if_strict(authorization=authorization, conn=conn)
    opps = _filter_opportunities(conn=conn, approval_status=approval_status, category=category)
    payload = [
        {
            "opportunity_id": o["opportunity_id"],
            "title": o["title"],
            "organization": o["organization"],
            "company_tier": o["company_tier"],
            "category": o["category"],
            "subcategory": o["subcategory"],
            "domain": o["domain"],
            "description": o["detailed_description"],
            "short_description": o["short_description"],
            "skills_required": o["skills_required"],
            "technologies_covered": o["technologies_covered"],
            "benefits": o["benefits"],
            "eligibility": {
                "qualification": o["eligible_qualifications"],
                "branches": o["eligible_branches"],
                "degrees": o["eligible_degrees"],
                "academic_year": o["eligible_academic_years"],
                "min_cgpa": o["min_cgpa"],
                "experience_requirements": o["experience_requirements"],
                "countries": o["eligible_countries"],
                "states": o["eligible_states"],
            },
            "mode": o["mode"],
            "location": o["location"],
            "duration": o["duration"],
            "stipend": o["stipend_or_prize"],
            "registration_fee": o["registration_fee"],
            "cost_type": o["cost_type"],
            "certificate_available": o["certificate_available"],
            "application_start_date": o["application_start_date"],
            "application_deadline": o["application_deadline"],
            "official_registration_url": o["official_registration_url"],
            "source_url": o["source_url"],
            "verification_date": o["verification_date"],
            "last_updated_date": o["last_updated_date"],
            "status": o["status"],
            "verification_status": o["verification_status"],
            "approval_status": o["approval_status"],
        }
        for o in opps
    ]
    return JSONResponse(
        content=payload,
        headers={"Content-Disposition": 'attachment; filename="skill_orbit_opportunities.json"'},
    )


@app.get("/api/export/csv")
def export_csv(
    approval_status: str = "Approved",
    category: Optional[str] = None,
    authorization: Optional[str] = Header(default=None),
    conn: sqlite3.Connection = Depends(get_db),
):
    if approval_status not in VALID_APPROVAL_STATUSES:
        raise HTTPException(status_code=400, detail="Invalid approval_status for export.")
    if approval_status != "Approved":
        require_admin_if_strict(authorization=authorization, conn=conn)
    opps = _filter_opportunities(conn=conn, approval_status=approval_status, category=category)
    output = io.StringIO()
    writer = csv.writer(output)
    headers = [
        "Opportunity ID",
        "Title",
        "Organization",
        "Company Tier",
        "Category",
        "Subcategory",
        "Domain",
        "Short Description",
        "Detailed Description",
        "Skills Required",
        "Technologies Covered",
        "Benefits",
        "Eligible Qualifications",
        "Eligible Branches",
        "Eligible Degrees",
        "Eligible Academic Years",
        "Min CGPA",
        "Experience Requirements",
        "Eligible Countries",
        "Eligible States",
        "Application Start Date",
        "Application Deadline",
        "Duration",
        "Registration Fee",
        "Cost Type",
        "Stipend / Prize",
        "Certificate Available",
        "Official Registration URL",
        "Mode",
        "Location",
        "Participation Type",
        "Team Size",
        "Selection Process",
        "Source URL",
        "Verification Date",
        "Last Updated Date",
        "Status",
        "Verification Status",
        "Approval Status",
    ]
    writer.writerow(headers)
    for o in opps:
        writer.writerow(
            [
                o["opportunity_id"],
                o["title"],
                o["organization"],
                o["company_tier"],
                o["category"],
                o["subcategory"],
                ", ".join(o["domain"]),
                o["short_description"],
                o["detailed_description"],
                ", ".join(o["skills_required"]),
                ", ".join(o["technologies_covered"]),
                o["benefits"],
                o["eligible_qualifications"],
                ", ".join(o["eligible_branches"]),
                ", ".join(o["eligible_degrees"]),
                o["eligible_academic_years"],
                o["min_cgpa"],
                o["experience_requirements"],
                o["eligible_countries"],
                o["eligible_states"],
                o["application_start_date"],
                o["application_deadline"],
                o["duration"],
                o["registration_fee"],
                o["cost_type"],
                o["stipend_or_prize"],
                o["certificate_available"],
                o["official_registration_url"],
                o["mode"],
                o["location"],
                o["participation_type"],
                o["team_size"],
                o["selection_process"],
                o["source_url"],
                o["verification_date"],
                o["last_updated_date"],
                o["status"],
                o["verification_status"],
                o["approval_status"],
            ]
        )

    output.seek(0)
    return StreamingResponse(
        iter([output.getvalue()]),
        media_type="text/csv",
        headers={"Content-Disposition": 'attachment; filename="skill_orbit_opportunities.csv"'},
    )


@app.get("/api/sources", response_model=List[SourceOut])
def list_sources(tier: Optional[str] = None, conn: sqlite3.Connection = Depends(get_db)):
    if tier and tier != "All":
        rows = conn.execute(
            "SELECT * FROM source_registry WHERE tier = ? ORDER BY tier, name", (tier,)
        ).fetchall()
    else:
        rows = conn.execute("SELECT * FROM source_registry ORDER BY tier, name").fetchall()
    return [row_to_source(r) for r in rows]


@app.post("/api/engine/run", response_model=DiscoveryRunOut)
def trigger_discovery(
    crawl_live: bool = False,
    max_sources: int = 5,
    use_search_engine: bool = False,
    _admin: Optional[dict] = Depends(require_admin_if_strict),
    conn: sqlite3.Connection = Depends(get_db),
):
    return run_discovery_cycle(
        conn, crawl_live=crawl_live, max_sources=max_sources, use_search_engine=use_search_engine
    )


@app.post("/api/engine/search-discover")
def trigger_search_discovery(
    query: str = "student internship course hackathon",
    scope: str = "all",
    category_hint: Optional[str] = None,
    max_results: int = 10,
    _admin: Optional[dict] = Depends(require_admin_if_strict),
    conn: sqlite3.Connection = Depends(get_db),
):
    """Search official company & government websites via search engine and queue new opportunities."""
    return ingest_search_discoveries(
        conn=conn,
        query=query,
        scope=scope,
        category_hint=category_hint,
        max_results=max_results,
    )


@app.post("/api/engine/sync-official-feeds")
def sync_official_feeds(
    auto_approve: bool = False,
    _admin: Optional[dict] = Depends(require_admin_if_strict),
    conn: Any = Depends(get_db),
):
    """Sync current running courses, events, and updates from official RSS feeds & APIs."""
    return sync_official_feeds_and_apis(conn, auto_approve=auto_approve)


@app.get("/api/engine/search-preview")
def preview_search_discovery(
    query: str = "student internship course hackathon",
    scope: str = "all",
    category_hint: Optional[str] = None,
    max_results: int = 10,
    _admin: Optional[dict] = Depends(require_admin_if_strict),
    conn: sqlite3.Connection = Depends(get_db),
):
    """Preview official opportunities discovered via search engine without inserting into DB."""
    items = search_official_opportunities(
        query=query,
        conn=conn,
        scope=scope,
        category_hint=category_hint,
        max_results=max_results,
    )
    return {"query": query, "scope": scope, "count": len(items), "items": items}


@app.get("/api/engine/logs", response_model=List[DiscoveryRunOut])
def list_discovery_logs(
    _admin: Optional[dict] = Depends(require_admin_if_strict),
    conn: sqlite3.Connection = Depends(get_db),
):
    rows = conn.execute("SELECT * FROM discovery_run_logs ORDER BY id DESC LIMIT 20").fetchall()
    return [dict(r) for r in rows]


@app.get("/api/notifications", response_model=List[NotificationOut])
def list_notifications(
    audience: Optional[str] = None,
    authorization: Optional[str] = Header(default=None),
    conn: sqlite3.Connection = Depends(get_db),
):
    if audience != "student":
        require_admin_if_strict(authorization=authorization, conn=conn)
    if audience:
        rows = conn.execute(
            "SELECT * FROM notifications WHERE audience = ? ORDER BY id DESC LIMIT 30", (audience,)
        ).fetchall()
    else:
        rows = conn.execute("SELECT * FROM notifications ORDER BY id DESC LIMIT 30").fetchall()
    return [row_to_notification(r) for r in rows]


@app.post("/api/notifications/{notif_id}/read")
def mark_notification_read(
    notif_id: int,
    current_user: dict = Depends(get_current_user),
    conn: sqlite3.Connection = Depends(get_db),
):
    if current_user.get("role") != "admin":
        raise HTTPException(status_code=403, detail="Only admins can mutate global notification state.")
    row = conn.execute("SELECT id FROM notifications WHERE id = ?", (notif_id,)).fetchone()
    if not row:
        raise HTTPException(status_code=404, detail="Notification not found")
    conn.execute("UPDATE notifications SET is_read = 1 WHERE id = ?", (notif_id,))
    conn.commit()
    return {"ok": True}


@app.get("/api/admin/verification/dry-run")
def admin_verification_dry_run(
    _admin: Optional[dict] = Depends(require_admin_if_strict),
    conn: sqlite3.Connection = Depends(get_db),
):
    """Run read-only intelligent verification dry run over authorized official sources."""
    from .services.opportunity_sync import dry_run_authorized_sources

    return dry_run_authorized_sources(conn)


@app.get("/api/admin/email/status")
def admin_email_status(
    _admin: Optional[dict] = Depends(require_admin_if_strict),
):
    """Return validated SMTP configuration status (no secrets) and recent delivery log."""
    from .services.email_service import get_delivery_log, validate_smtp_config

    return {
        "smtp": validate_smtp_config(),
        "recent_deliveries": get_delivery_log()[-20:],
    }


@app.post("/api/admin/email/test")
def admin_email_test(
    recipient: Optional[str] = None,
    _admin: Optional[dict] = Depends(require_admin_if_strict),
):
    """Admin-only SMTP test endpoint. Reports missing config without fabricating delivery."""
    from .services.email_service import send_email, validate_smtp_config

    cfg = validate_smtp_config()
    target = (recipient or os.getenv("ADMIN_ALERT_EMAIL") or "").strip()
    if not cfg["configured"]:
        return {
            "ok": False,
            "status": "smtp_not_configured",
            "missing": cfg["missing"],
        }
    if not target:
        raise HTTPException(status_code=400, detail="Recipient email or ADMIN_ALERT_EMAIL is required.")
    res = send_email(
        recipient=target,
        subject="SkillOrbit SMTP Configuration Test",
        body="This is a verified SkillOrbit administrator SMTP test message.",
        event_type="admin_smtp_test",
        reference_id=f"test-{int(datetime.now(timezone.utc).timestamp())}",
    )
    return {"ok": res["status"] == "sent", **res}


@app.get("/api/admin/sources/health")
def admin_sources_health(
    _admin: Optional[dict] = Depends(require_admin_if_strict),
    conn: sqlite3.Connection = Depends(get_db),
):
    """Return source registry health summary, unsupported endpoints, and pending/approved counts."""
    from .integrations.rss_clients import AUTHORIZED_RSS_SOURCES, UNSUPPORTED_RSS_SOURCES

    reg_rows = conn.execute(
        "SELECT name, organization, tier, official_domain, is_active, last_checked_at, last_status, opportunities_found "
        "FROM source_registry ORDER BY id ASC"
    ).fetchall()
    pending_cnt = conn.execute(
        "SELECT COUNT(*) AS cnt FROM opportunities WHERE approval_status = 'Pending'"
    ).fetchone()["cnt"]
    return {
        "active_registry_sources": sum(1 for r in reg_rows if r["is_active"]),
        "total_registry_sources": len(reg_rows),
        "authorized_rss_feeds": len(AUTHORIZED_RSS_SOURCES),
        "unsupported_sources": UNSUPPORTED_RSS_SOURCES,
        "pending_verification_count": pending_cnt,
        "sources": [dict(r) for r in reg_rows],
    }

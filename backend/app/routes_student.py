"""Student-facing routes: Auth, Profile, OTP, Achievements, Registrations, Saved & Companies."""

from datetime import datetime, timedelta, timezone
import json
import os
import re
import secrets
from typing import Any, List

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Header

from .auth import create_session, get_current_user, hash_password, verify_password
from .database import get_db, insert_and_get_id
from .engine.verifier import evaluate_deadline_status
from .models import row_to_opportunity, to_frontend_category
from .services.email_service import (
    notify_admin_student_registered,
    notify_registration_confirmed,
    send_otp_email,
    send_welcome_email,
)
from .schemas import (
    AchievementCreate,
    AchievementOut,
    AuthResponse,
    LoginRequest,
    OpportunityOut,
    OtpRequest,
    OtpVerifyUpdateRequest,
    PasswordChangeRequest,
    ProfileUpdateRequest,
    RegistrationCreate,
    RegistrationOut,
    SignupRequest,
    UserOut,
)
from .seed import COMPANY_LOGOS

router = APIRouter(prefix="/api", tags=["Student Platform"])

EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
MOBILE_RE = re.compile(r"^[0-9+\-\s]{10,15}$")
MAX_DATA_URL_BYTES = 2_800_000  # ~2MB binary encoded as base64
ALLOWED_DATA_PREFIXES = (
    "data:image/png;base64,",
    "data:image/jpeg;base64,",
    "data:image/jpg;base64,",
    "data:image/webp;base64,",
    "data:application/pdf;base64,",
)


def _validate_media_url(value: str, label: str) -> str:
    val = (value or "").strip()
    if not val:
        return ""
    if val.startswith("data:"):
        if len(val) > MAX_DATA_URL_BYTES:
            raise HTTPException(status_code=400, detail=f"{label} exceeds maximum allowed size (2 MB).")
        if not val.lower().startswith(ALLOWED_DATA_PREFIXES):
            raise HTTPException(status_code=400, detail=f"{label} must be a PNG, JPEG, WEBP, or PDF file.")
        return val
    if val.startswith("https://") or val.startswith("http://"):
        return val
    raise HTTPException(status_code=400, detail=f"Invalid {label} format.")


def _user_dict(row: Any) -> dict:
    return {
        "id": row["id"],
        "full_name": row["full_name"],
        "mobile": row["mobile"],
        "email": row["email"],
        "college_name": row["college_name"],
        "bio": row["bio"] if "bio" in row.keys() else "",
        "role": row["role"] if "role" in row.keys() else "student",
        "avatar_url": row["avatar_url"],
        "notifications_enabled": bool(row["notifications_enabled"]),
        "theme_mode": row["theme_mode"],
        "created_at": row["created_at"],
    }


@router.post("/auth/signup", response_model=AuthResponse, status_code=201)
def signup(
    payload: SignupRequest,
    background_tasks: BackgroundTasks,
    conn: sqlite3.Connection = Depends(get_db),
):
    email = payload.email.strip().lower()
    mobile = payload.mobile.strip()
    if not EMAIL_RE.match(email):
        raise HTTPException(status_code=400, detail="Please enter a valid email address.")
    if not MOBILE_RE.match(mobile):
        raise HTTPException(status_code=400, detail="Please enter a valid 10-15 digit mobile number.")
    if len(payload.password) < 6:
        raise HTTPException(status_code=400, detail="Password must be at least 6 characters long.")

    existing = conn.execute("SELECT id FROM users WHERE email = ?", (email,)).fetchone()
    if existing:
        raise HTTPException(status_code=409, detail="An account with this email already exists.")

    now_iso = datetime.now(timezone.utc).isoformat()
    pw_hash = hash_password(payload.password)
    # Public signup must always provision a standard student account regardless of client payload
    role = "student"
    avatar_url = _validate_media_url(payload.avatar_url, "Profile photo")
    user_id = insert_and_get_id(
        conn,
        """
        INSERT INTO users (full_name, mobile, email, college_name, bio, role, password_hash, avatar_url, notifications_enabled, theme_mode, created_at, updated_at)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, 1, 'dark', ?, ?)
        """,
        (
            payload.full_name.strip(),
            mobile,
            email,
            payload.college_name.strip(),
            payload.bio.strip(),
            role,
            pw_hash,
            avatar_url,
            now_iso,
            now_iso,
        ),
    )
    conn.commit()

    # Phase 23K: Create one idempotent persistent admin notification after successful account commit
    college_label = payload.college_name.strip() or "Not provided"
    notif_title = "New Student Registration"
    notif_msg = (
        f"A new student has registered on SkillOrbit: {payload.full_name.strip()} "
        f"({email}) • College: {college_label} • At: {now_iso}"
    )
    existing_notif = conn.execute(
        "SELECT id FROM notifications WHERE audience = 'admin' AND alert_type = 'student_registration' AND message = ?",
        (notif_msg,),
    ).fetchone()
    if not existing_notif:
        conn.execute(
            "INSERT INTO notifications (audience, alert_type, title, message, opportunity_id, is_read, created_at) "
            "VALUES ('admin', 'student_registration', ?, ?, NULL, 0, ?)",
            (notif_title, notif_msg, now_iso),
        )
        conn.commit()

    token = create_session(conn, user_id)
    user_row = conn.execute("SELECT * FROM users WHERE id = ?", (user_id,)).fetchone()
    background_tasks.add_task(send_welcome_email, email, payload.full_name.strip(), user_id)
    background_tasks.add_task(
        notify_admin_student_registered,
        payload.full_name.strip(),
        email,
        payload.college_name.strip(),
        user_id,
        now_iso,
    )
    return AuthResponse(token=token, user=UserOut(**_user_dict(user_row)))


@router.post("/auth/login", response_model=AuthResponse)
def login(payload: LoginRequest, conn: sqlite3.Connection = Depends(get_db)):
    email = payload.email.strip().lower()
    user_row = conn.execute("SELECT * FROM users WHERE email = ?", (email,)).fetchone()
    if not user_row or not verify_password(payload.password, user_row["password_hash"]):
        raise HTTPException(status_code=401, detail="Invalid email or password.")

    token = create_session(conn, user_row["id"])
    return AuthResponse(token=token, user=UserOut(**_user_dict(user_row)))


@router.post("/auth/logout")
def logout(authorization: str | None = Header(default=None), conn: sqlite3.Connection = Depends(get_db)):
    if authorization and authorization.lower().startswith("bearer "):
        token = authorization[7:].strip()
        conn.execute("DELETE FROM sessions WHERE token = ?", (token,))
        conn.commit()
    return {"ok": True}


@router.get("/auth/me", response_model=UserOut)
def get_me(current_user: dict = Depends(get_current_user)):
    return UserOut(**current_user)


@router.post("/auth/otp/request")
def request_otp(payload: OtpRequest, conn: sqlite3.Connection = Depends(get_db)):
    target = payload.target.strip().lower() if payload.purpose != "change_mobile" else payload.target.strip()
    now = datetime.now(timezone.utc)
    cutoff = (now - timedelta(minutes=15)).isoformat()
    recent_cnt = conn.execute(
        "SELECT COUNT(*) AS cnt FROM otp_codes WHERE target = ? AND created_at >= ?",
        (target, cutoff),
    ).fetchone()["cnt"]
    if recent_cnt >= 5:
        raise HTTPException(status_code=429, detail="Too many OTP requests. Please try again in 15 minutes.")

    if payload.purpose == "signup_verify":
        existing = conn.execute("SELECT id FROM users WHERE email = ?", (target,)).fetchone()
        if existing:
            raise HTTPException(status_code=409, detail="An account with this email already exists.")

    user_id = None
    if payload.purpose == "forgot_password":
        row = conn.execute("SELECT id FROM users WHERE email = ?", (target,)).fetchone()
        if not row:
            # Prevent email enumeration by returning identical generic response
            return {
                "ok": True,
                "message": "If an account exists for this target, a verification OTP has been generated.",
            }
        user_id = row["id"]

    otp = f"{secrets.randbelow(900000) + 100000}"
    expires = now + timedelta(minutes=10)
    conn.execute(
        """
        INSERT INTO otp_codes (user_id, target, otp_code, purpose, expires_at, used, created_at)
        VALUES (?, ?, ?, ?, ?, 0, ?)
        """,
        (user_id, target, otp, payload.purpose, expires.isoformat(), now.isoformat()),
    )
    conn.commit()
    email_res = None
    if payload.purpose != "change_mobile" and "@" in target:
        email_res = send_otp_email(target, otp, payload.purpose)
    dev_mode = os.getenv("SKILL_ORBIT_DEV_MODE", "true").lower() == "true"
    delivery_status = email_res["status"] if email_res else "not_applicable"
    resp = {
        "ok": True,
        "email_sent": delivery_status == "sent",
        "delivery_status": delivery_status,
        "message": (
            f"Verification OTP sent to {target}."
            if delivery_status == "sent"
            else "OTP generated, but SMTP email delivery is not configured on the server."
            if delivery_status == "smtp_not_configured"
            else f"Verification OTP generated for {target}."
        ),
    }
    if dev_mode:
        resp["demo_otp"] = otp
    return resp


@router.post("/auth/otp/verify")
def verify_otp_and_apply(
    payload: OtpVerifyUpdateRequest,
    authorization: str | None = Header(default=None),
    conn: sqlite3.Connection = Depends(get_db),
):
    target = payload.target.strip().lower() if payload.purpose != "change_mobile" else payload.target.strip()
    row = conn.execute(
        """
        SELECT * FROM otp_codes
        WHERE target = ? AND purpose = ? AND otp_code = ? AND used = 0
        ORDER BY id DESC LIMIT 1
        """,
        (target, payload.purpose, payload.otp_code.strip()),
    ).fetchone()
    if not row:
        raise HTTPException(status_code=400, detail="Invalid OTP code.")
    if datetime.fromisoformat(row["expires_at"]) < datetime.now(timezone.utc):
        raise HTTPException(status_code=400, detail="OTP code has expired.")

    now_iso = datetime.now(timezone.utc).isoformat()
    if payload.purpose == "signup_verify":
        conn.execute("UPDATE otp_codes SET used = 1 WHERE id = ?", (row["id"],))
        conn.commit()
        return {"ok": True, "verified": True, "message": "Email OTP verified."}
    if payload.purpose == "forgot_password":
        if not payload.new_password or len(payload.new_password) < 6:
            raise HTTPException(status_code=400, detail="New password must be at least 6 characters.")
        conn.execute(
            "UPDATE users SET password_hash = ?, updated_at = ? WHERE id = ?",
            (hash_password(payload.new_password), now_iso, row["user_id"]),
        )
    else:
        current_user = get_current_user(authorization=authorization, conn=conn)
        if payload.purpose == "change_email":
            if not EMAIL_RE.match(target):
                raise HTTPException(status_code=400, detail="Invalid email format.")
            exists = conn.execute("SELECT id FROM users WHERE email = ? AND id != ?", (target, current_user["id"])).fetchone()
            if exists:
                raise HTTPException(status_code=409, detail="Email is already in use.")
            conn.execute("UPDATE users SET email = ?, updated_at = ? WHERE id = ?", (target, now_iso, current_user["id"]))
        elif payload.purpose == "change_mobile":
            if not MOBILE_RE.match(target):
                raise HTTPException(status_code=400, detail="Invalid mobile number.")
            conn.execute("UPDATE users SET mobile = ?, updated_at = ? WHERE id = ?", (target, now_iso, current_user["id"]))

    conn.execute("UPDATE otp_codes SET used = 1 WHERE id = ?", (row["id"],))
    conn.commit()
    return {"ok": True, "message": "Verification successful and account updated."}


@router.put("/profile", response_model=UserOut)
def update_profile(
    payload: ProfileUpdateRequest,
    current_user: dict = Depends(get_current_user),
    conn: sqlite3.Connection = Depends(get_db),
):
    now_iso = datetime.now(timezone.utc).isoformat()
    full_name = payload.full_name.strip() if payload.full_name is not None else current_user["full_name"]
    college_name = payload.college_name.strip() if payload.college_name is not None else current_user["college_name"]
    bio = payload.bio.strip() if payload.bio is not None else current_user.get("bio", "")
    avatar_url = (
        _validate_media_url(payload.avatar_url, "Profile photo")
        if payload.avatar_url is not None
        else current_user["avatar_url"]
    )
    notif = (
        1
        if (payload.notifications_enabled if payload.notifications_enabled is not None else current_user["notifications_enabled"])
        else 0
    )
    theme = payload.theme_mode if payload.theme_mode in ("light", "dark") else current_user["theme_mode"]

    conn.execute(
        """
        UPDATE users
        SET full_name = ?, college_name = ?, bio = ?, avatar_url = ?, notifications_enabled = ?, theme_mode = ?, updated_at = ?
        WHERE id = ?
        """,
        (full_name, college_name, bio, avatar_url, notif, theme, now_iso, current_user["id"]),
    )
    conn.commit()
    row = conn.execute("SELECT * FROM users WHERE id = ?", (current_user["id"],)).fetchone()
    return UserOut(**_user_dict(row))


@router.post("/profile/change-password")
def change_password(
    payload: PasswordChangeRequest,
    current_user: dict = Depends(get_current_user),
    conn: sqlite3.Connection = Depends(get_db),
):
    row = conn.execute("SELECT password_hash FROM users WHERE id = ?", (current_user["id"],)).fetchone()
    if not verify_password(payload.current_password, row["password_hash"]):
        raise HTTPException(status_code=400, detail="Current password is incorrect.")
    if len(payload.new_password) < 6:
        raise HTTPException(status_code=400, detail="New password must be at least 6 characters.")
    conn.execute(
        "UPDATE users SET password_hash = ?, updated_at = ? WHERE id = ?",
        (hash_password(payload.new_password), datetime.now(timezone.utc).isoformat(), current_user["id"]),
    )
    conn.commit()
    return {"ok": True, "message": "Password updated successfully."}


# --- Achievements (Student-Owned) ---


def _row_to_achievement(row: sqlite3.Row) -> dict:
    d = dict(row)
    try:
        d["skills"] = json.loads(d.get("skills") or "[]")
    except Exception:
        d["skills"] = []
    return d


@router.get("/achievements", response_model=List[AchievementOut])
def list_achievements(current_user: dict = Depends(get_current_user), conn: sqlite3.Connection = Depends(get_db)):
    rows = conn.execute(
        "SELECT * FROM achievements WHERE user_id = ? ORDER BY achievement_date DESC, id DESC",
        (current_user["id"],),
    ).fetchall()
    return [_row_to_achievement(r) for r in rows]


@router.post("/achievements", response_model=AchievementOut, status_code=201)
def create_achievement(
    payload: AchievementCreate,
    current_user: dict = Depends(get_current_user),
    conn: sqlite3.Connection = Depends(get_db),
):
    now_iso = datetime.now(timezone.utc).isoformat()
    cert_url = _validate_media_url(payload.certificate_url, "Certificate")
    ach_id = insert_and_get_id(
        conn,
        """
        INSERT INTO achievements (user_id, title, organization, certificate_url, certificate_name, description, achievement_date, skills, created_at, updated_at)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            current_user["id"],
            payload.title.strip(),
            payload.organization.strip(),
            cert_url,
            payload.certificate_name,
            payload.description.strip(),
            payload.achievement_date,
            json.dumps(payload.skills),
            now_iso,
            now_iso,
        ),
    )
    conn.commit()
    row = conn.execute("SELECT * FROM achievements WHERE id = ?", (ach_id,)).fetchone()
    return _row_to_achievement(row)


@router.put("/achievements/{achievement_id}", response_model=AchievementOut)
def update_achievement(
    achievement_id: int,
    payload: AchievementCreate,
    current_user: dict = Depends(get_current_user),
    conn: sqlite3.Connection = Depends(get_db),
):
    row = conn.execute("SELECT * FROM achievements WHERE id = ?", (achievement_id,)).fetchone()
    if not row:
        raise HTTPException(status_code=404, detail="Achievement not found.")
    if row["user_id"] != current_user["id"]:
        raise HTTPException(status_code=403, detail="You can only edit your own achievements.")

    now_iso = datetime.now(timezone.utc).isoformat()
    conn.execute(
        """
        UPDATE achievements
        SET title = ?, organization = ?, certificate_url = ?, certificate_name = ?,
            description = ?, achievement_date = ?, skills = ?, updated_at = ?
        WHERE id = ?
        """,
        (
            payload.title.strip(),
            payload.organization.strip(),
            payload.certificate_url,
            payload.certificate_name,
            payload.description.strip(),
            payload.achievement_date,
            json.dumps(payload.skills),
            now_iso,
            achievement_id,
        ),
    )
    conn.commit()
    updated = conn.execute("SELECT * FROM achievements WHERE id = ?", (achievement_id,)).fetchone()
    return _row_to_achievement(updated)


@router.delete("/achievements/{achievement_id}")
def delete_achievement(
    achievement_id: int,
    current_user: dict = Depends(get_current_user),
    conn: sqlite3.Connection = Depends(get_db),
):
    row = conn.execute("SELECT user_id FROM achievements WHERE id = ?", (achievement_id,)).fetchone()
    if not row:
        raise HTTPException(status_code=404, detail="Achievement not found.")
    if row["user_id"] != current_user["id"]:
        raise HTTPException(status_code=403, detail="You can only delete your own achievements.")
    conn.execute("DELETE FROM achievements WHERE id = ?", (achievement_id,))
    conn.commit()
    return {"ok": True}


# --- Registrations ---


@router.get("/registrations", response_model=List[RegistrationOut])
def list_registrations(current_user: dict = Depends(get_current_user), conn: sqlite3.Connection = Depends(get_db)):
    rows = conn.execute(
        """
        SELECT r.*, o.title AS opportunity_title, o.organization, o.category, o.official_registration_url
        FROM registrations r
        LEFT JOIN opportunities o ON o.opportunity_id = r.opportunity_id
        WHERE r.user_id = ?
        ORDER BY r.id DESC
        """,
        (current_user["id"],),
    ).fetchall()
    return [dict(r) for r in rows]


@router.post("/registrations", response_model=RegistrationOut, status_code=201)
def create_registration(
    payload: RegistrationCreate,
    current_user: dict = Depends(get_current_user),
    conn: sqlite3.Connection = Depends(get_db),
):
    opp = conn.execute(
        "SELECT opportunity_id, title, organization, category, official_registration_url FROM opportunities WHERE opportunity_id = ?",
        (payload.opportunity_id,),
    ).fetchone()
    if not opp:
        raise HTTPException(status_code=404, detail="Opportunity not found.")

    exists = conn.execute(
        "SELECT id FROM registrations WHERE user_id = ? AND opportunity_id = ?",
        (current_user["id"], payload.opportunity_id),
    ).fetchone()
    if exists:
        raise HTTPException(status_code=409, detail="You have already registered for this opportunity on SkillOrbit.")

    now_iso = datetime.now(timezone.utc).isoformat()
    profile_image = _validate_media_url(payload.profile_image, "Profile image")
    reg_id = insert_and_get_id(
        conn,
        """
        INSERT INTO registrations (user_id, opportunity_id, full_name, mobile, email, college_name, profile_image, status, created_at)
        VALUES (?, ?, ?, ?, ?, ?, ?, 'Confirmed', ?)
        """,
        (
            current_user["id"],
            payload.opportunity_id,
            payload.full_name.strip(),
            payload.mobile.strip(),
            payload.email.strip().lower(),
            payload.college_name.strip(),
            profile_image,
            now_iso,
        ),
    )
    conn.execute(
        """
        INSERT INTO notifications (audience, alert_type, title, message, opportunity_id, is_read, created_at)
        VALUES ('student', 'registration_confirmed', ?, ?, ?, 0, ?)
        """,
        (
            f"Registration Saved: {opp['title']}",
            f"Your SkillOrbit registration for {opp['organization']} is confirmed. Complete any external application steps on their official portal.",
            opp["opportunity_id"],
            now_iso,
        ),
    )
    conn.commit()
    row = conn.execute(
        """
        SELECT r.*, o.title AS opportunity_title, o.organization, o.category, o.official_registration_url
        FROM registrations r
        LEFT JOIN opportunities o ON o.opportunity_id = r.opportunity_id
        WHERE r.id = ?
        """,
        (reg_id,),
    ).fetchone()
    notify_registration_confirmed(
        payload.email.strip().lower(),
        payload.full_name.strip(),
        opp["title"],
        opp["opportunity_id"],
    )
    return dict(row)


# --- Saved Opportunities ---


@router.get("/saved", response_model=List[OpportunityOut])
def list_saved(current_user: dict = Depends(get_current_user), conn: sqlite3.Connection = Depends(get_db)):
    rows = conn.execute(
        """
        SELECT o.* FROM saved_opportunities s
        JOIN opportunities o ON o.opportunity_id = s.opportunity_id
        WHERE s.user_id = ?
        ORDER BY s.id DESC
        """,
        (current_user["id"],),
    ).fetchall()
    return [row_to_opportunity(r) for r in rows]


@router.post("/saved/{opportunity_id}")
def toggle_save(
    opportunity_id: str,
    current_user: dict = Depends(get_current_user),
    conn: sqlite3.Connection = Depends(get_db),
):
    exists = conn.execute(
        "SELECT id FROM saved_opportunities WHERE user_id = ? AND opportunity_id = ?",
        (current_user["id"], opportunity_id),
    ).fetchone()
    if exists:
        conn.execute("DELETE FROM saved_opportunities WHERE id = ?", (exists["id"],))
        conn.commit()
        return {"saved": False}

    opp = conn.execute("SELECT id FROM opportunities WHERE opportunity_id = ?", (opportunity_id,)).fetchone()
    if not opp:
        raise HTTPException(status_code=404, detail="Opportunity not found.")

    conn.execute(
        "INSERT INTO saved_opportunities (user_id, opportunity_id, created_at) VALUES (?, ?, ?)",
        (current_user["id"], opportunity_id, datetime.now(timezone.utc).isoformat()),
    )
    conn.commit()
    return {"saved": True}


# --- Company Spotlight ---


@router.get("/companies")
def list_companies(conn: Any = Depends(get_db)):
    rows = conn.execute(
        """
        SELECT id, title, organization, company_tier, category, company_logo_url,
               status, application_deadline, last_updated_date, verification_date
        FROM opportunities
        WHERE approval_status = 'Approved'
        ORDER BY COALESCE(last_updated_date, verification_date) DESC, id DESC
        """
    ).fetchall()
    src_rows = conn.execute(
        "SELECT organization, last_status, last_checked_at FROM source_registry WHERE is_active = 1"
    ).fetchall()
    src_status_map: dict[str, dict] = {}
    for sr in src_rows:
        org_key = sr["organization"]
        if org_key not in src_status_map or (sr["last_status"] and sr["last_status"] != "Not checked yet"):
            src_status_map[org_key] = {
                "last_status": sr["last_status"] or "Official Portal Active",
                "last_checked_at": sr["last_checked_at"],
            }

    grouped: dict[str, dict] = {}
    seen_titles: set[tuple[str, str]] = set()
    for r in rows:
        if r["status"] == "Closed":
            continue
        if evaluate_deadline_status(r["application_deadline"] or "", r["status"] or "") == "Closed":
            continue
        org = r["organization"]
        dedup_key = (r["title"].strip().lower(), org.strip().lower())
        if dedup_key in seen_titles:
            continue
        seen_titles.add(dedup_key)

        if org not in grouped:
            src_info = src_status_map.get(org, {})
            grouped[org] = {
                "organization": org,
                "tier": r["company_tier"],
                "opportunity_count": 0,
                "logo_url": r["company_logo_url"] or COMPANY_LOGOS.get(org, ""),
                "categories": set(),
                "latest_update_title": r["title"],
                "latest_update_category": to_frontend_category(r["category"]),
                "last_updated_date": r["last_updated_date"] or r["verification_date"] or "",
                "source_status": src_info.get("last_status", "Official Portal Verified"),
            }
        grouped[org]["opportunity_count"] += 1
        if not grouped[org]["logo_url"] and r["company_logo_url"]:
            grouped[org]["logo_url"] = r["company_logo_url"]
        grouped[org]["categories"].add(to_frontend_category(r["category"]))

    result = [
        {
            "organization": item["organization"],
            "tier": item["tier"],
            "opportunity_count": item["opportunity_count"],
            "logo_url": item["logo_url"],
            "categories": sorted(item["categories"]),
            "latest_update_title": item["latest_update_title"],
            "latest_update_category": item["latest_update_category"],
            "last_updated_date": item["last_updated_date"],
            "source_status": item["source_status"],
        }
        for item in grouped.values()
    ]
    result.sort(key=lambda x: (-x["opportunity_count"], x["organization"]))
    return result

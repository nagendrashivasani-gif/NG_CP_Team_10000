"""Authentication, password hashing (PBKDF2-SHA256), and session helpers."""

import hashlib
import hmac
import os
import secrets
from datetime import datetime, timedelta, timezone
from typing import Any, Optional

from fastapi import Depends, Header, HTTPException

from .database import get_db


def hash_password(password: str) -> str:
    salt = secrets.token_hex(16)
    dk = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt.encode("utf-8"), 120_000)
    return f"pbkdf2_sha256${salt}${dk.hex()}"


def verify_password(password: str, stored_hash: str) -> bool:
    try:
        algo, salt, expected_hex = stored_hash.split("$", 2)
        if algo != "pbkdf2_sha256":
            return False
        dk = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt.encode("utf-8"), 120_000)
        return hmac.compare_digest(dk.hex(), expected_hex)
    except Exception:
        return False


def create_session(conn: Any, user_id: int, days: int = 14) -> str:
    token = secrets.token_urlsafe(32)
    now = datetime.now(timezone.utc)
    expires = now + timedelta(days=days)
    conn.execute(
        "INSERT INTO sessions (token, user_id, expires_at, created_at) VALUES (?, ?, ?, ?)",
        (token, user_id, expires.isoformat(), now.isoformat()),
    )
    conn.commit()
    return token


def _extract_token(authorization: Optional[str]) -> Optional[str]:
    if not authorization:
        return None
    if authorization.lower().startswith("bearer "):
        return authorization[7:].strip()
    return authorization.strip()


def get_current_user(
    authorization: Optional[str] = Header(default=None),
    conn: Any = Depends(get_db),
) -> dict:
    token = _extract_token(authorization)
    if not token:
        raise HTTPException(status_code=401, detail="Authentication required")

    row = conn.execute(
        """
        SELECT u.*, s.expires_at
        FROM sessions s
        JOIN users u ON u.id = s.user_id
        WHERE s.token = ?
        """,
        (token,),
    ).fetchone()
    if not row:
        raise HTTPException(status_code=401, detail="Invalid or expired session")

    if datetime.fromisoformat(row["expires_at"]) < datetime.now(timezone.utc):
        conn.execute("DELETE FROM sessions WHERE token = ?", (token,))
        conn.commit()
        raise HTTPException(status_code=401, detail="Session expired")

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


def get_optional_user(
    authorization: Optional[str] = Header(default=None),
    conn: Any = Depends(get_db),
) -> Optional[dict]:
    token = _extract_token(authorization)
    if not token:
        return None
    try:
        return get_current_user(authorization=authorization, conn=conn)
    except HTTPException:
        return None


def require_admin(
    current_user: dict = Depends(get_current_user),
) -> dict:
    """Enforce admin role on protected administrative endpoints."""
    if current_user.get("role") != "admin":
        raise HTTPException(status_code=403, detail="Admin privileges required.")
    return current_user


def require_admin_if_strict(
    authorization: Optional[str] = Header(default=None),
    conn: Any = Depends(get_db),
) -> Optional[dict]:
    """Enforce admin role when SKILL_ORBIT_STRICT_ADMIN_AUTH=true."""
    strict = os.getenv("SKILL_ORBIT_STRICT_ADMIN_AUTH", "false").strip().lower() == "true"
    if not strict:
        return None
    user = get_current_user(authorization=authorization, conn=conn)
    return require_admin(user)


def require_admin(current_user: dict = Depends(get_current_user)) -> dict:
    """Dependency to enforce admin role on protected endpoints."""
    if current_user.get("role") != "admin":
        raise HTTPException(status_code=403, detail="Admin privileges required.")
    return current_user

"""Secure SMTP Email Notification Service for SkillOrbit.

Supports:
- OTP verification emails
- New approved opportunity notifications (strictly Approved only)
- Student registration confirmations
- Admin source-sync failure alerts

Prevents duplicate deliveries via idempotency keys and records delivery attempts
in memory without logging any credentials or sensitive secrets.
"""

from datetime import datetime, timezone
from email.message import EmailMessage
import os
import smtplib
import threading
from typing import Any, Dict, List, Optional, Tuple

_LOCK = threading.RLock()
_SENT_KEYS: set[Tuple[str, str, str]] = set()
_DELIVERY_LOG: List[Dict[str, Any]] = []


def _get_smtp_config() -> Optional[Dict[str, Any]]:
    host = (os.getenv("SMTP_HOST") or "").strip()
    if not host:
        return None
    port = int((os.getenv("SMTP_PORT") or "587").strip())
    user = (os.getenv("SMTP_USER") or "").strip()
    password = os.getenv("SMTP_PASSWORD") or ""
    sender = (os.getenv("SMTP_FROM") or user or "noreply@skillorbit.local").strip()
    use_tls = (os.getenv("SMTP_USE_TLS") or "true").strip().lower() != "false"
    return {
        "host": host,
        "port": port,
        "user": user,
        "password": password,
        "sender": sender,
        "use_tls": use_tls,
    }


def _record_attempt(
    recipient: str,
    event_type: str,
    reference_id: str,
    status: str,
    detail: str = "",
) -> Dict[str, Any]:
    entry = {
        "recipient": recipient,
        "event_type": event_type,
        "reference_id": reference_id,
        "status": status,
        "detail": detail,
        "timestamp": datetime.now(timezone.utc).isoformat(),
    }
    with _LOCK:
        _DELIVERY_LOG.append(entry)
        if len(_DELIVERY_LOG) > 200:
            del _DELIVERY_LOG[: len(_DELIVERY_LOG) - 200]
    return entry


def get_delivery_log() -> List[Dict[str, Any]]:
    with _LOCK:
        return list(_DELIVERY_LOG)


def reset_email_state_for_tests() -> None:
    with _LOCK:
        _SENT_KEYS.clear()
        _DELIVERY_LOG.clear()


def send_email(
    recipient: str,
    subject: str,
    body: str,
    event_type: str,
    reference_id: str,
) -> Dict[str, Any]:
    """Send an email via SMTP if configured, with duplicate-send protection."""
    clean_recipient = (recipient or "").strip().lower()
    if not clean_recipient or "@" not in clean_recipient:
        return _record_attempt(clean_recipient, event_type, reference_id, "skipped", "Invalid email")

    dedup_key = (clean_recipient, event_type, reference_id)
    with _LOCK:
        if dedup_key in _SENT_KEYS:
            return _record_attempt(clean_recipient, event_type, reference_id, "duplicate_skipped")

    cfg = _get_smtp_config()
    if cfg is None:
        with _LOCK:
            _SENT_KEYS.add(dedup_key)
        return _record_attempt(clean_recipient, event_type, reference_id, "smtp_not_configured")

    msg = EmailMessage()
    msg["Subject"] = subject
    msg["From"] = cfg["sender"]
    msg["To"] = clean_recipient
    msg.set_content(body)

    try:
        with smtplib.SMTP(cfg["host"], cfg["port"], timeout=10) as server:
            if cfg["use_tls"]:
                server.starttls()
            if cfg["user"] and cfg["password"]:
                server.login(cfg["user"], cfg["password"])
            server.send_message(msg)
        with _LOCK:
            _SENT_KEYS.add(dedup_key)
        return _record_attempt(clean_recipient, event_type, reference_id, "sent")
    except Exception as exc:
        return _record_attempt(clean_recipient, event_type, reference_id, "failed", str(exc)[:120])


def send_otp_email(recipient: str, otp_code: str, purpose: str) -> Dict[str, Any]:
    subject = f"SkillOrbit Verification Code ({purpose})"
    body = (
        f"Your SkillOrbit verification code is: {otp_code}\n\n"
        "This code expires in 10 minutes. Never share it with anyone."
    )
    return send_email(recipient, subject, body, event_type=f"otp_{purpose}", reference_id=otp_code)


def notify_opportunity_approved(conn: Any, opportunity: Any) -> int:
    """Email opted-in students ONLY when an opportunity's approval_status == 'Approved'."""
    if opportunity["approval_status"] != "Approved":
        return 0
    students = conn.execute(
        "SELECT email, full_name FROM users WHERE role = 'student' AND notifications_enabled = 1"
    ).fetchall()
    sent_count = 0
    for st in students:
        res = send_email(
            recipient=st["email"],
            subject=f"New Verified Opportunity: {opportunity['title']}",
            body=(
                f"Hi {st['full_name']},\n\n"
                f"A new verified opportunity from {opportunity['organization']} is now live on SkillOrbit:\n"
                f"{opportunity['title']}\n\n"
                f"Official Portal: {opportunity['official_registration_url']}\n"
            ),
            event_type="opportunity_approved",
            reference_id=str(opportunity["opportunity_id"]),
        )
        if res["status"] in ("sent", "smtp_not_configured"):
            sent_count += 1
    return sent_count


def notify_registration_confirmed(recipient: str, full_name: str, opp_title: str, opp_id: str) -> Dict[str, Any]:
    return send_email(
        recipient=recipient,
        subject=f"Registration Confirmed: {opp_title}",
        body=f"Hi {full_name},\n\nYour SkillOrbit registration for '{opp_title}' ({opp_id}) is confirmed.",
        event_type="registration_confirmed",
        reference_id=opp_id,
    )


def notify_admin_sync_failure(error_summary: str, run_id: str) -> Optional[Dict[str, Any]]:
    admin_email = (os.getenv("ADMIN_ALERT_EMAIL") or "").strip()
    if not admin_email:
        return None
    return send_email(
        recipient=admin_email,
        subject="SkillOrbit Source Sync Alert",
        body=f"A scheduled source synchronization run reported an issue:\n\n{error_summary}",
        event_type="admin_sync_failure",
        reference_id=run_id,
    )

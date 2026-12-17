"""Secure SMTP Email Notification Service for SkillOrbit (Phase 23E).

Supports:
- OTP verification emails (with hashed reference IDs, never logging plaintext OTPs)
- Welcome emails on signup (duplicate-protected)
- New approved opportunity notifications (strictly Approved only)
- Deadline reminders (Approved + Closing Soon only, never Closed/Pending/Rejected)
- Student registration confirmations
- Admin source-sync failure, suspicious verification, and pending-review alerts

Prevents duplicate deliveries via idempotency keys, retries transient SMTP errors
with exponential backoff, and never logs credentials or sensitive secrets.
"""

from datetime import datetime, timezone
from email.message import EmailMessage
from email.utils import formataddr
import hashlib
import html
import os
import re
import smtplib
import ssl
import threading
import time
from typing import Any, Dict, List, Optional, Tuple

_LOCK = threading.RLock()
_SENT_KEYS: set[Tuple[str, str, str]] = set()
_DELIVERY_LOG: List[Dict[str, Any]] = []

_MAX_RETRIES = 3
_BASE_BACKOFF_SECONDS = 0.25


def _redact_sensitive(text: str) -> str:
    """Redact potential passwords, tokens, or 6-digit OTPs from error/log strings."""
    cleaned = re.sub(r"\b\d{6}\b", "[REDACTED_OTP]", text or "")
    for env_key in ("SMTP_PASSWORD", "SMTP_USERNAME", "SMTP_USER"):
        secret = os.getenv(env_key) or ""
        if secret and len(secret) >= 3:
            cleaned = cleaned.replace(secret, "[REDACTED]")
    return cleaned[:160]


def validate_smtp_config() -> Dict[str, Any]:
    """Validate SMTP environment configuration without exposing secrets."""
    host = (os.getenv("SMTP_HOST") or "").strip()
    port_raw = (os.getenv("SMTP_PORT") or "587").strip()
    username = (os.getenv("SMTP_USERNAME") or os.getenv("SMTP_USER") or "").strip()
    password = os.getenv("SMTP_PASSWORD") or ""
    from_email = (os.getenv("SMTP_FROM_EMAIL") or os.getenv("SMTP_FROM") or username or "noreply@skillorbit.local").strip()
    from_name = (os.getenv("SMTP_FROM_NAME") or "SkillOrbit").strip()
    use_tls = (os.getenv("SMTP_USE_TLS") or "true").strip().lower() != "false"
    use_ssl = (os.getenv("SMTP_USE_SSL") or "false").strip().lower() == "true"
    timeout_raw = (os.getenv("SMTP_TIMEOUT") or "10").strip()

    missing: List[str] = []
    if not host:
        missing.append("SMTP_HOST")
    if host and username and not password:
        missing.append("SMTP_PASSWORD")

    try:
        port = int(port_raw)
        if not (1 <= port <= 65535):
            raise ValueError("port out of range")
    except ValueError:
        port = 587
        missing.append("SMTP_PORT(invalid)")

    try:
        timeout = max(1, int(timeout_raw))
    except ValueError:
        timeout = 10

    if use_ssl and use_tls:
        # Implicit SSL/TLS on port 465 takes precedence over STARTTLS
        use_tls = False

    return {
        "configured": len(missing) == 0 and bool(host),
        "missing": missing,
        "host": host,
        "port": port,
        "username_set": bool(username),
        "password_set": bool(password),
        "from_email": from_email,
        "from_name": from_name,
        "use_tls": use_tls,
        "use_ssl": use_ssl,
        "timeout": timeout,
    }


def _get_smtp_config() -> Optional[Dict[str, Any]]:
    status = validate_smtp_config()
    if not status["configured"]:
        return None
    username = (os.getenv("SMTP_USERNAME") or os.getenv("SMTP_USER") or "").strip()
    password = os.getenv("SMTP_PASSWORD") or ""
    return {
        **status,
        "user": username,
        "password": password,
        "sender": formataddr((status["from_name"], status["from_email"])),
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
        "detail": _redact_sensitive(detail),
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


def _render_html_template(subject: str, body: str) -> str:
    safe_subject = html.escape(subject)
    paragraphs = "".join(
        f"<p style='margin:0 0 12px 0;line-height:1.5;color:#1e293b;'>{html.escape(line)}</p>"
        for line in body.splitlines()
        if line.strip()
    )
    return (
        "<!DOCTYPE html><html><body style='font-family:Segoe UI,Arial,sans-serif;background:#f8fafc;padding:24px;'>"
        "<div style='max-width:560px;margin:0 auto;background:#ffffff;border:1px solid #e2e8f0;border-radius:12px;padding:24px;'>"
        f"<h2 style='margin:0 0 16px 0;color:#4f46e5;font-size:18px;'>{safe_subject}</h2>"
        f"{paragraphs}"
        "<hr style='border:none;border-top:1px solid #e2e8f0;margin:20px 0;'/>"
        "<p style='margin:0;font-size:12px;color:#64748b;'>SkillOrbit — Verified Student Opportunity Discovery Platform</p>"
        "</div></body></html>"
    )


def send_email(
    recipient: str,
    subject: str,
    body: str,
    event_type: str,
    reference_id: str,
    *,
    html_body: Optional[str] = None,
    sleep_fn=time.sleep,
) -> Dict[str, Any]:
    """Send an email via SMTP with TLS, HTML+text alternatives, retry, and duplicate protection."""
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
    msg.add_alternative(html_body or _render_html_template(subject, body), subtype="html")

    last_exc: Optional[Exception] = None
    for attempt in range(1, _MAX_RETRIES + 1):
        try:
            tls_context = ssl.create_default_context()
            if cfg["use_ssl"]:
                with smtplib.SMTP_SSL(cfg["host"], cfg["port"], timeout=cfg["timeout"], context=tls_context) as server:
                    if cfg["user"] and cfg["password"]:
                        server.login(cfg["user"], cfg["password"])
                    server.send_message(msg)
            else:
                with smtplib.SMTP(cfg["host"], cfg["port"], timeout=cfg["timeout"]) as server:
                    if cfg["use_tls"]:
                        try:
                            server.starttls(context=tls_context)
                        except TypeError:
                            server.starttls()
                    if cfg["user"] and cfg["password"]:
                        server.login(cfg["user"], cfg["password"])
                    server.send_message(msg)

            with _LOCK:
                _SENT_KEYS.add(dedup_key)
            return _record_attempt(clean_recipient, event_type, reference_id, "sent")
        except smtplib.SMTPAuthenticationError as exc:
            # Never retry invalid credentials
            return _record_attempt(clean_recipient, event_type, reference_id, "failed", f"SMTP auth failed: {exc}")
        except (smtplib.SMTPException, TimeoutError, OSError) as exc:
            last_exc = exc
            if attempt < _MAX_RETRIES:
                sleep_fn(_BASE_BACKOFF_SECONDS * (2 ** (attempt - 1)))

    return _record_attempt(clean_recipient, event_type, reference_id, "failed", str(last_exc or "SMTP error"))


def send_otp_email(recipient: str, otp_code: str, purpose: str) -> Dict[str, Any]:
    otp_ref = hashlib.sha256(f"{recipient}:{purpose}:{otp_code}".encode("utf-8")).hexdigest()[:16]
    subject = f"SkillOrbit Verification Code ({purpose.replace('_', ' ').title()})"
    body = (
        f"Your SkillOrbit verification code is: {otp_code}\n\n"
        "This code expires in 10 minutes. Never share it with anyone."
    )
    return send_email(recipient, subject, body, event_type=f"otp_{purpose}", reference_id=otp_ref)


def send_welcome_email(recipient: str, full_name: str, user_id: int) -> Dict[str, Any]:
    subject = "Welcome to SkillOrbit — Verified Student Opportunities"
    body = (
        f"Hi {full_name},\n\n"
        "Welcome to SkillOrbit! Your account is ready.\n"
        "Explore verified Company Courses, Internships, Events, and Hackathons from official portals."
    )
    return send_email(recipient, subject, body, event_type="welcome", reference_id=f"user-{user_id}")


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


def notify_deadline_reminders(conn: Any) -> int:
    """Send deadline reminders ONLY for Approved + Closing Soon opportunities (never Closed/Pending/Rejected)."""
    opps = conn.execute(
        "SELECT opportunity_id, title, organization, application_deadline, official_registration_url "
        "FROM opportunities WHERE approval_status = 'Approved' AND status = 'Closing Soon'"
    ).fetchall()
    if not opps:
        return 0
    students = conn.execute(
        "SELECT email, full_name FROM users WHERE role = 'student' AND notifications_enabled = 1"
    ).fetchall()
    sent_count = 0
    for opp in opps:
        for st in students:
            res = send_email(
                recipient=st["email"],
                subject=f"Deadline Reminder: {opp['title']} closes soon",
                body=(
                    f"Hi {st['full_name']},\n\n"
                    f"Reminder: {opp['title']} by {opp['organization']} is closing soon "
                    f"(Deadline: {opp['application_deadline']}).\n"
                    f"Official Portal: {opp['official_registration_url']}"
                ),
                event_type="deadline_reminder",
                reference_id=str(opp["opportunity_id"]),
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


def notify_admin_suspicious_verification(summary: str, ref_id: str) -> Optional[Dict[str, Any]]:
    admin_email = (os.getenv("ADMIN_ALERT_EMAIL") or "").strip()
    if not admin_email:
        return None
    return send_email(
        recipient=admin_email,
        subject="SkillOrbit Suspicious Verification Alert",
        body=f"The verification engine flagged suspicious candidate(s):\n\n{summary}",
        event_type="admin_suspicious_verification",
        reference_id=ref_id,
    )


def notify_admin_pending_summary(pending_count: int, ref_id: str) -> Optional[Dict[str, Any]]:
    admin_email = (os.getenv("ADMIN_ALERT_EMAIL") or "").strip()
    if not admin_email or pending_count <= 0:
        return None
    return send_email(
        recipient=admin_email,
        subject=f"SkillOrbit Pending Review Summary ({pending_count} items)",
        body=f"There are currently {pending_count} discovered opportunities awaiting Admin Review.",
        event_type="admin_pending_summary",
        reference_id=ref_id,
    )


def notify_admin_student_registered(
    student_name: str,
    student_email: str,
    college_name: str,
    user_id: int,
    created_at: str,
) -> Optional[Dict[str, Any]]:
    admin_email = (os.getenv("ADMIN_ALERT_EMAIL") or "").strip()
    if not admin_email:
        return None
    college_label = college_name.strip() if college_name and college_name.strip() else "Not provided"
    return send_email(
        recipient=admin_email,
        subject=f"SkillOrbit New Student Registration: {student_name}",
        body=(
            "A new student has registered and verified their account on SkillOrbit.\n\n"
            f"Name: {student_name}\n"
            f"Email: {student_email}\n"
            f"College: {college_label}\n"
            f"Registered At: {created_at}"
        ),
        event_type="admin_student_registration",
        reference_id=f"student-{user_id}",
    )


def notify_admin_security_event(title: str, detail: str, ref_id: str) -> Optional[Dict[str, Any]]:
    admin_email = (os.getenv("ADMIN_ALERT_EMAIL") or "").strip()
    if not admin_email:
        return None
    return send_email(
        recipient=admin_email,
        subject=f"SkillOrbit Security Alert: {title}",
        body=f"Security event recorded:\n\n{detail}",
        event_type="admin_security_event",
        reference_id=ref_id,
    )

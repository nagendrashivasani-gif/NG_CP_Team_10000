# SkillOrbit SMTP Setup Guide

## Required Environment Variables (`backend/.env`)
```env
SMTP_HOST=smtp.gmail.com
SMTP_PORT=587
SMTP_USERNAME=your-email@gmail.com
SMTP_PASSWORD=your-16-char-app-password
SMTP_FROM_EMAIL=your-email@gmail.com
SMTP_FROM_NAME=SkillOrbit
SMTP_USE_TLS=true
SMTP_USE_SSL=false
SMTP_TIMEOUT=10
ADMIN_ALERT_EMAIL=your-admin-alert@gmail.com
SKILL_ORBIT_DEV_MODE=false
```

## Notes
- For Gmail, enable 2-Step Verification and generate an **App Password** for `SMTP_PASSWORD`.
- `SKILL_ORBIT_DEV_MODE=false` ensures `demo_otp` is never returned in `/api/auth/otp/request` responses.
- Verify status via `GET /api/admin/email/status` (never prints secrets) and test via `POST /api/admin/email/test`.

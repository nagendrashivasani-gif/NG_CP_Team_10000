# SkillOrbit Notification & Alert System

## Audience Separation
- **Student Notifications (`audience = 'student'`):** Publicly readable student alerts; students cannot query `audience = 'admin'` (`403 Forbidden`) and cannot mutate global `is_read` state.
- **Admin Notifications (`audience = 'admin'`):** Strictly protected by `require_admin_if_strict`.

## Categories in Central Notification Center
1. **Student Registration:** Triggered automatically after `POST /api/auth/signup` commits a verified student account (idempotent).
2. **Opportunity Management:** New discoveries, approvals, rejections, and closing-soon items.
3. **Source Monitoring:** Sync failures, HTTP errors, and zero-result warnings.
4. **Verification Engine:** Suspicious URLs, spoofing rejections, and review summaries.
5. **Email System:** Missing SMTP configuration or delivery/auth failures.
6. **Security:** Unauthorized access or escalation alerts.

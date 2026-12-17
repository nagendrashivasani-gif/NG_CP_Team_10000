# SkillOrbit API Documentation

## Public & Student Endpoints
- `GET /api/health` — Backend & Supabase PostgreSQL connectivity status.
- `GET /api/opportunities` — Lists `Approved` opportunities (supports `category`, `search`; `Pending`/`All` require admin Bearer auth).
- `GET /api/companies` — Company Spotlight grouped by organization.
- `GET /api/stats` — Aggregate opportunity and source counts.
- `POST /api/auth/otp/request` & `POST /api/auth/otp/verify` — OTP generation & verification (`signup_verify`, `forgot_password`, `change_email`, `change_mobile`).
- `POST /api/auth/signup` / `POST /api/auth/login` / `POST /api/auth/logout` / `GET /api/auth/me`
- `GET/PUT /api/profile`, `POST /api/profile/change-password`
- `GET/POST/PUT/DELETE /api/achievements`, `GET/POST /api/registrations`, `GET/POST /api/saved`

## Admin Endpoints (`Authorization: Bearer <admin_token>`)
- `GET /api/admin/overview` — Control Center KPIs & system health.
- `GET /api/admin/students`, `GET /api/admin/students/{id}`, `/registrations`, `/achievements`
- `GET /api/admin/notifications`, `POST /api/admin/notifications/read-all`, `POST /api/notifications/{id}/read`
- `GET /api/admin/verification/dry-run` — Read-only Verification Engine (23C-1.0) evaluation.
- `GET /api/admin/sources/health`, `GET /api/admin/email/status`, `POST /api/admin/email/test`
- `POST /api/opportunities`, `POST /api/opportunities/{id}/approve|reject`, `POST /api/opportunities/verify-url`
- `POST /api/engine/run`, `POST /api/engine/search-discover`, `GET /api/engine/logs`

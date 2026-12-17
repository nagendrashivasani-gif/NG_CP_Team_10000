# SkillOrbit Admin Control Center Guide

## Accessing the Admin Dashboard
1. Sign in at `/login` using an account whose `role` in Supabase `users` is `'admin'`.
2. Public `/signup` always forces `role = 'student'`. Admin promotion requires explicit database approval.
3. All `/api/admin/*`, `/api/engine/*`, and `/api/opportunities/{id}/approve|reject` endpoints require `Authorization: Bearer <token>` when `SKILL_ORBIT_STRICT_ADMIN_AUTH=true`.

## Control Center Sections (`/admin`)
- **Overview & Stats:** Live counts of students, registrations, total/approved/pending/rejected opportunities, closing-soon items, active/failed sources, unread admin alerts, database status, and APScheduler status.
- **Verification Engine (23C-1.0):** Run a read-only dry-run (`GET /api/admin/verification/dry-run`) to inspect scores and classifications without writing to Supabase. Production auto-approval remains disabled (`false`) by default.
- **Pending Verification Queue:** Inspect official source URLs and Approve or Reject discovered opportunities.
- **Student Management:** Search/filter verified students and inspect registration history and achievements.
- **Central Notification Center:** Filter alerts by category, mark individual alerts read, or Mark All Read.
- **Source Health & SMTP Status:** View active portals, authorized RSS feeds, unsupported/blocked endpoints, and live SMTP configuration status.

# SkillOrbit Database Schema (`supabase_schema.sql`)

## Tables (10 Core Tables)
1. `opportunities` — Stores `Company Courses`, `Internships`, `Events`, and `Hackathons` with `approval_status` (`Pending`, `Approved`, `Rejected`) and `content_hash`.
2. `users` — Stores both `student` and `admin` accounts (`role` column), `password_hash`, profile fields, and `notifications_enabled`.
3. `sessions` — Bearer session tokens with `ON DELETE CASCADE` to `users(id)`.
4. `otp_codes` — Ephemeral 6-digit OTPs with 10-minute expiry and `used` flag.
5. `registrations` — Student opportunity registrations (`UNIQUE(user_id, opportunity_id)`).
6. `saved_opportunities` — Student bookmarks (`UNIQUE(user_id, opportunity_id)`).
7. `achievements` — Student certificates and portfolio items (`ON DELETE CASCADE` to `users(id)`).
8. `notifications` — Persistent `admin` and `student` notifications with `alert_type` and `is_read`.
9. `source_registry` — 39 official Tier 1, Tier 2, and Government of India portals.
10. `discovery_run_logs` — Audit logs for scheduled and manual discovery runs.

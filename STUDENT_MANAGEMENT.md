# SkillOrbit Student Management

## Admin Student Endpoints (`backend/app/routes_admin.py`)
All endpoints enforce `Depends(require_admin_if_strict)` (`401` if unauthenticated, `403` for student tokens):
- `GET /api/admin/students`: Supports `q` (name/email search), `date_from`, `date_to`, `page`, and `page_size`.
- `GET /api/admin/students/{student_id}`: Returns safe profile metadata, registration count, saved count, and achievement count.
- `GET /api/admin/students/{student_id}/registrations`: Returns the student's opportunity registration history.
- `GET /api/admin/students/{student_id}/achievements`: Returns uploaded achievements and skills.

## Privacy & Data Integrity
- Never exposes `password_hash`, `otp_code`, or session `token` values.
- Fields not stored in the `users` table (`course_branch`, `year_of_study`) are reported honestly as `"Not provided"`.
- Students can access only their own records via `/api/profile`, `/api/registrations`, `/api/saved`, and `/api/achievements`.

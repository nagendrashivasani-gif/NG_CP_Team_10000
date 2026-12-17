# SkillOrbit — Verified Student Opportunity Discovery Platform

SkillOrbit is a centralized student opportunity platform connecting students with verified **Company Courses**, **Internships**, **Events**, and **Hackathons** from official Tier 1, Tier 2, and Government of India portals.

## Architecture
- **Frontend:** Next.js 15 + React 19 + Tailwind CSS (`D:\NewProject\frontend`)
- **Backend:** Python FastAPI (`D:\NewProject\backend`)
- **Database:** Supabase PostgreSQL 17.12 via `pg8000` (with local SQLite fallback for isolated tests)
- **Scheduler:** APScheduler (6-hour source sync, 24-hour expiry check, `max_instances=1`, `coalesce=True`, `--workers 1`)
- **Email:** Secure SMTP (`STARTTLS` / `SMTP_SSL`) with HTML + plain-text templates and exponential backoff

## Quick Start (Local Development)
1. **Backend:**
   ```powershell
   cd D:\NewProject\backend
   .\.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000 --workers 1
   ```
2. **Frontend:**
   ```powershell
   cd D:\NewProject\frontend
   npm run build
   npm run start
   ```

## Documentation Index
- [ARCHITECTURE.md](./ARCHITECTURE.md)
- [ADMIN_GUIDE.md](./ADMIN_GUIDE.md)
- [STUDENT_MANAGEMENT.md](./STUDENT_MANAGEMENT.md)
- [NOTIFICATIONS.md](./NOTIFICATIONS.md)
- [SMTP_SETUP.md](./SMTP_SETUP.md)
- [DATABASE_SCHEMA.md](./DATABASE_SCHEMA.md)
- [SECURITY.md](./SECURITY.md)
- [API_DOCUMENTATION.md](./API_DOCUMENTATION.md)
- [PHASE_HISTORY.md](./PHASE_HISTORY.md)

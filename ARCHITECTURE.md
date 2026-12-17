# SkillOrbit System Architecture

## High-Level Flow
```
Next.js 15 Frontend (port 3000)
  ├── /api/* rewrite proxy ──► Python FastAPI Backend (port 8000, --workers 1)
  │                              ├── pg8000 Connection Pool ──► Supabase PostgreSQL 17.12
  │                              ├── APScheduler (6h sync / 24h expiry)
  │                              ├── Verification Engine (23C-1.0)
  │                              ├── Official API & RSS Integrations (HTTPX + feedparser)
  │                              └── SMTP Email Service (STARTTLS / SMTP_SSL)
```

## Core Components
- **Frontend (`frontend/src/`):** App Router pages for Student Dashboard (`/`), Category Listings (`/courses`, `/internships`, `/events`), Search (`/search`), Achievements (`/achievements`), Profile (`/profile`), Auth (`/login`, `/signup`), and Admin Control Center (`/admin`), backed by `useLivePolling` (30–45s visibility-aware polling).
- **Backend (`backend/app/`):**
  - `main.py`: Opportunity, source, export, discovery engine, and admin health/verification routes.
  - `routes_student.py`: OTP-verified student signup, login, profile, achievements, registrations, saved opportunities, and company spotlight.
  - `routes_admin.py`: Admin Control Center overview, student directory/details, and central notification center.
  - `services/verification_engine.py`: Rule-based 0–100 scoring, anti-spoofing, and dry-run classification.
  - `services/email_service.py`: Idempotent SMTP delivery with retries and secret redaction.

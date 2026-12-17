# SkillOrbit Security Architecture

- **Authentication & Role Hardening:**
  - Passwords hashed with PBKDF2-SHA256 (`auth.py`).
  - Public signup (`POST /api/auth/signup`) forces `role = "student"` server-side (Phase 23H).
  - `SKILL_ORBIT_STRICT_ADMIN_AUTH=true` enforces `401`/`403` on all admin endpoints.
- **SSRF & Redirect Protection (`verifier.py`):**
  - `is_safe_public_url()` rejects non-HTTP(S) schemes, `localhost`, loopback, link-local, private IPv4/IPv6 literals, and DNS resolutions to private IPs.
  - `safe_http_get()` disables automatic redirects (`follow_redirects=False`) and validates every redirect hop (max 5 hops, loop detection, TLS verification enabled).
  - *Known Limitation:* Standard `socket.getaddrinfo()` pre-flight validation carries a Low-risk DNS-rebinding TOCTOU window.
- **Secrets & Privacy:**
  - Supabase PostgreSQL credentials and SMTP passwords remain strictly server-side in `backend/.env`.
  - `email_service._redact_sensitive()` strips OTPs and SMTP secrets from delivery logs.

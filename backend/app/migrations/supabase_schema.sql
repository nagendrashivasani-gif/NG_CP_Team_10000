-- SkillOrbit Supabase PostgreSQL Schema
-- Idempotent DDL covering all 10 tables, constraints, and indexes.

CREATE TABLE IF NOT EXISTS opportunities (
    id INTEGER GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    opportunity_id TEXT UNIQUE NOT NULL,
    title TEXT NOT NULL,
    organization TEXT NOT NULL,
    company_tier TEXT NOT NULL DEFAULT 'Other',
    category TEXT NOT NULL,
    subcategory TEXT NOT NULL DEFAULT 'Not Specified',
    domain TEXT NOT NULL DEFAULT '[]',
    short_description TEXT NOT NULL DEFAULT 'Not Specified',
    detailed_description TEXT NOT NULL DEFAULT 'Not Specified',
    skills_required TEXT NOT NULL DEFAULT '[]',
    technologies_covered TEXT NOT NULL DEFAULT '[]',
    benefits TEXT NOT NULL DEFAULT 'Not Specified',

    eligible_qualifications TEXT NOT NULL DEFAULT 'Not Specified',
    eligible_branches TEXT NOT NULL DEFAULT '[]',
    eligible_degrees TEXT NOT NULL DEFAULT '[]',
    eligible_academic_years TEXT NOT NULL DEFAULT 'Not Specified',
    min_cgpa TEXT NOT NULL DEFAULT 'Not Specified',
    required_skills TEXT NOT NULL DEFAULT 'Not Specified',
    experience_requirements TEXT NOT NULL DEFAULT 'Not Specified',
    eligible_countries TEXT NOT NULL DEFAULT 'Not Specified',
    eligible_states TEXT NOT NULL DEFAULT 'Not Specified',
    other_eligibility TEXT NOT NULL DEFAULT 'Not Specified',
    eligibility_summary TEXT NOT NULL DEFAULT 'All Students',

    application_start_date TEXT NOT NULL DEFAULT 'Not Specified',
    application_deadline TEXT NOT NULL DEFAULT 'Not Specified',
    event_start_date TEXT NOT NULL DEFAULT 'Not Specified',
    event_end_date TEXT NOT NULL DEFAULT 'Not Specified',
    duration TEXT NOT NULL DEFAULT 'Not Specified',
    application_process TEXT NOT NULL DEFAULT 'Not Specified',
    registration_fee TEXT NOT NULL DEFAULT 'Not Specified',
    cost_type TEXT NOT NULL DEFAULT 'Not Specified',
    stipend_or_prize TEXT NOT NULL DEFAULT 'Not Specified',
    certificate_available TEXT NOT NULL DEFAULT 'Not Specified',
    official_registration_url TEXT NOT NULL,

    mode TEXT NOT NULL DEFAULT 'Online',
    location TEXT NOT NULL DEFAULT 'India',
    available_seats TEXT NOT NULL DEFAULT 'Not Specified',
    participation_type TEXT NOT NULL DEFAULT 'Not Specified',
    team_size TEXT NOT NULL DEFAULT 'Not Specified',
    selection_process TEXT NOT NULL DEFAULT 'Not Specified',
    assessment_details TEXT NOT NULL DEFAULT 'Not Specified',
    contact_email TEXT NOT NULL DEFAULT 'Not Specified',
    contact_info TEXT NOT NULL DEFAULT 'Not Specified',
    source_url TEXT NOT NULL,
    verification_date TEXT NOT NULL,
    last_updated_date TEXT NOT NULL DEFAULT 'Not Specified',
    status TEXT NOT NULL DEFAULT 'Open',

    verification_status TEXT NOT NULL DEFAULT 'Official source verified',
    approval_status TEXT NOT NULL DEFAULT 'Pending',
    admin_notes TEXT NOT NULL DEFAULT '',
    content_hash TEXT NOT NULL,
    is_duplicate INTEGER NOT NULL DEFAULT 0,
    company_logo_url TEXT NOT NULL DEFAULT '',
    poster_url TEXT NOT NULL DEFAULT '',
    whatsapp_group_url TEXT NOT NULL DEFAULT '',
    is_featured INTEGER NOT NULL DEFAULT 0,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_opportunities_status ON opportunities(approval_status, status);
CREATE INDEX IF NOT EXISTS idx_opportunities_category ON opportunities(category);
CREATE INDEX IF NOT EXISTS idx_opportunities_hash ON opportunities(content_hash);

CREATE TABLE IF NOT EXISTS source_registry (
    id INTEGER GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    name TEXT UNIQUE NOT NULL,
    organization TEXT NOT NULL,
    tier TEXT NOT NULL,
    official_domain TEXT NOT NULL,
    portal_url TEXT NOT NULL,
    monitoring_frequency TEXT NOT NULL DEFAULT 'Daily',
    is_active INTEGER NOT NULL DEFAULT 1,
    last_checked_at TEXT,
    last_status TEXT NOT NULL DEFAULT 'Pending',
    opportunities_found INTEGER NOT NULL DEFAULT 0
);

CREATE TABLE IF NOT EXISTS discovery_run_logs (
    id INTEGER GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    started_at TEXT NOT NULL,
    finished_at TEXT,
    sources_checked INTEGER NOT NULL DEFAULT 0,
    new_discovered INTEGER NOT NULL DEFAULT 0,
    updated_count INTEGER NOT NULL DEFAULT 0,
    closing_soon_count INTEGER NOT NULL DEFAULT 0,
    expired_marked INTEGER NOT NULL DEFAULT 0,
    duplicates_skipped INTEGER NOT NULL DEFAULT 0,
    summary TEXT NOT NULL DEFAULT ''
);

CREATE TABLE IF NOT EXISTS notifications (
    id INTEGER GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    audience TEXT NOT NULL DEFAULT 'admin',
    alert_type TEXT NOT NULL,
    title TEXT NOT NULL,
    message TEXT NOT NULL,
    opportunity_id TEXT,
    is_read INTEGER NOT NULL DEFAULT 0,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS users (
    id INTEGER GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    full_name TEXT NOT NULL,
    mobile TEXT NOT NULL,
    email TEXT UNIQUE NOT NULL,
    college_name TEXT NOT NULL DEFAULT '',
    bio TEXT NOT NULL DEFAULT '',
    role TEXT NOT NULL DEFAULT 'student',
    password_hash TEXT NOT NULL,
    avatar_url TEXT NOT NULL DEFAULT '',
    notifications_enabled INTEGER NOT NULL DEFAULT 1,
    theme_mode TEXT NOT NULL DEFAULT 'dark',
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS sessions (
    token TEXT PRIMARY KEY,
    user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    expires_at TEXT NOT NULL,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS achievements (
    id INTEGER GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    title TEXT NOT NULL,
    organization TEXT NOT NULL,
    certificate_url TEXT NOT NULL DEFAULT '',
    certificate_name TEXT NOT NULL DEFAULT '',
    description TEXT NOT NULL DEFAULT '',
    achievement_date TEXT NOT NULL DEFAULT '',
    skills TEXT NOT NULL DEFAULT '[]',
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS registrations (
    id INTEGER GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    opportunity_id TEXT NOT NULL,
    full_name TEXT NOT NULL,
    mobile TEXT NOT NULL,
    email TEXT NOT NULL,
    college_name TEXT NOT NULL DEFAULT '',
    profile_image TEXT NOT NULL DEFAULT '',
    status TEXT NOT NULL DEFAULT 'Confirmed',
    created_at TEXT NOT NULL,
    UNIQUE(user_id, opportunity_id)
);

CREATE TABLE IF NOT EXISTS saved_opportunities (
    id INTEGER GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    opportunity_id TEXT NOT NULL,
    created_at TEXT NOT NULL,
    UNIQUE(user_id, opportunity_id)
);

CREATE TABLE IF NOT EXISTS otp_codes (
    id INTEGER GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    user_id INTEGER,
    target TEXT NOT NULL,
    otp_code TEXT NOT NULL,
    purpose TEXT NOT NULL,
    expires_at TEXT NOT NULL,
    used INTEGER NOT NULL DEFAULT 0,
    created_at TEXT NOT NULL
);

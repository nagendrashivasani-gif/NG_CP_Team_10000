import os
import sqlite3
from unittest.mock import MagicMock, patch

from app import database

BACKEND_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
SCHEMA_SQL = os.path.join(BACKEND_DIR, "app", "migrations", "supabase_schema.sql")
PREP_DIR = os.path.join(BACKEND_DIR, "app", "migrations", "prepared")

EXPECTED_TABLES = {
    "opportunities",
    "source_registry",
    "discovery_run_logs",
    "notifications",
    "users",
    "sessions",
    "achievements",
    "registrations",
    "saved_opportunities",
    "otp_codes",
}


def test_sqlite_readonly_schema_inspection():
    db_path = os.path.join(BACKEND_DIR, "skill_orbit.db")
    conn = sqlite3.connect(f"file:{db_path}?mode=ro", uri=True)
    tables = {
        r[0]
        for r in conn.execute(
            "SELECT name FROM sqlite_master WHERE type='table' AND name != 'sqlite_sequence'"
        ).fetchall()
    }
    conn.close()
    assert EXPECTED_TABLES.issubset(tables)


def test_postgres_schema_inspection_mocked(monkeypatch):
    monkeypatch.setenv("DATABASE_URL", "postgresql://postgres.ref:pw@pooler.supabase.com:5432/postgres")
    monkeypatch.delenv("SKILL_ORBIT_FORCE_SQLITE", raising=False)

    mock_cursor = MagicMock()
    mock_cursor.description = [("table_name",)]
    mock_cursor.fetchall.return_value = [(t,) for t in sorted(EXPECTED_TABLES)]

    mock_conn = MagicMock()
    mock_conn.cursor.return_value = mock_cursor

    with patch("pg8000.dbapi.connect", return_value=mock_conn):
        with database.db_session() as conn:
            rows = conn.execute(
                "SELECT table_name FROM information_schema.tables WHERE table_schema = 'public'"
            ).fetchall()
            found = {r["table_name"] for r in rows}
            assert found == EXPECTED_TABLES
        database.close_pool()


def test_supabase_schema_sql_covers_all_tables_and_identity():
    with open(SCHEMA_SQL, "r", encoding="utf-8") as f:
        sql = f.read()

    for table in EXPECTED_TABLES:
        assert f"CREATE TABLE IF NOT EXISTS {table}" in sql
    assert "AUTOINCREMENT" not in sql
    assert "GENERATED ALWAYS AS IDENTITY PRIMARY KEY" in sql


def test_prepared_constraints_and_indexes_script():
    path = os.path.join(PREP_DIR, "01_schema_constraints_and_indexes.sql")
    with open(path, "r", encoding="utf-8") as f:
        sql = f.read()

    assert "BEGIN;" in sql and "COMMIT;" in sql
    assert "fk_registrations_opportunity" in sql
    assert "fk_saved_opportunities_opportunity" in sql
    assert "fk_otp_codes_user" in sql
    assert "idx_achievements_user_id" in sql
    assert "idx_sessions_user_id" in sql
    assert "idx_notifications_audience_read" in sql
    assert "idx_sources_tier" in sql


def test_category_normalization_and_rollback_consistency():
    norm_path = os.path.join(PREP_DIR, "02_category_normalization.sql")
    rb_path = os.path.join(PREP_DIR, "03_rollback.sql")

    with open(norm_path, "r", encoding="utf-8") as f:
        norm_sql = f.read()
    with open(rb_path, "r", encoding="utf-8") as f:
        rb_sql = f.read()

    for target_cat in ("Company Courses", "Internships", "Events", "Hackathons"):
        assert target_cat in norm_sql
    for target_cat in ("Company Courses", "Internships", "Hackathons"):
        assert target_cat in rb_sql

    assert "chk_opportunities_category" in norm_sql
    assert "DROP CONSTRAINT IF EXISTS chk_opportunities_category" in rb_sql
    assert "DROP CONSTRAINT IF EXISTS fk_registrations_opportunity" in rb_sql
    assert "DROP CONSTRAINT IF EXISTS fk_saved_opportunities_opportunity" in rb_sql
    assert "DROP CONSTRAINT IF EXISTS fk_otp_codes_user" in rb_sql

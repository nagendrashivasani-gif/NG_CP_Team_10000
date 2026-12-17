import os
import sqlite3
import tempfile
import pytest
from fastapi.testclient import TestClient

from app.main import _expand_category_filter, app
import app.database as db_mod

PREP_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "app", "migrations", "prepared"))


def test_isolated_sqlite_fk_restrict_category_check_and_id_rollback():
    """Tests FK RESTRICT on registrations, duplicate prevention, category normalization, and ID-mapped rollback."""
    with tempfile.NamedTemporaryFile(suffix=".db", delete=False) as tf:
        temp_db = tf.name

    try:
        conn = sqlite3.connect(temp_db)
        conn.execute("PRAGMA foreign_keys = ON")
        conn.executescript(
            """
            CREATE TABLE users (id INTEGER PRIMARY KEY AUTOINCREMENT, email TEXT UNIQUE NOT NULL);
            CREATE TABLE opportunities (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                opportunity_id TEXT UNIQUE NOT NULL,
                category TEXT NOT NULL
            );
            CREATE TABLE registrations (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
                opportunity_id TEXT NOT NULL REFERENCES opportunities(opportunity_id) ON DELETE RESTRICT,
                UNIQUE(user_id, opportunity_id)
            );
            CREATE TABLE otp_codes (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER REFERENCES users(id) ON DELETE CASCADE,
                otp_code TEXT NOT NULL
            );
            """
        )

        # Synthetic seed including Training vs Skill Development + post-migration record
        conn.execute("INSERT INTO users (email) VALUES ('synth@test.local')")
        conn.execute("INSERT INTO opportunities (opportunity_id, category) VALUES ('SKO-0007', 'Skill Development')")
        conn.execute("INSERT INTO opportunities (opportunity_id, category) VALUES ('SKO-0014', 'Training')")
        conn.execute("INSERT INTO opportunities (opportunity_id, category) VALUES ('SKO-0001', 'Internship')")
        conn.execute("INSERT INTO opportunities (opportunity_id, category) VALUES ('SKO-0006', 'Hackathon')")
        conn.execute("INSERT INTO registrations (user_id, opportunity_id) VALUES (1, 'SKO-0007')")
        conn.execute("INSERT INTO otp_codes (user_id, otp_code) VALUES (1, '123456')")

        # Duplicate registration prevention
        with pytest.raises(sqlite3.IntegrityError):
            conn.execute("INSERT INTO registrations (user_id, opportunity_id) VALUES (1, 'SKO-0007')")

        # FK enforcement (invalid opportunity_id)
        with pytest.raises(sqlite3.IntegrityError):
            conn.execute("INSERT INTO registrations (user_id, opportunity_id) VALUES (1, 'NOPE-999')")

        # ON DELETE RESTRICT protects historical student registrations
        with pytest.raises(sqlite3.IntegrityError):
            conn.execute("DELETE FROM opportunities WHERE opportunity_id = 'SKO-0007'")

        # Category normalization
        conn.execute("UPDATE opportunities SET category = 'Company Courses' WHERE category IN ('Skill Development', 'Training')")
        conn.execute("UPDATE opportunities SET category = 'Internships' WHERE category = 'Internship'")
        conn.execute("UPDATE opportunities SET category = 'Hackathons' WHERE category = 'Hackathon'")

        # Simulate a new post-migration record
        conn.execute("INSERT INTO opportunities (opportunity_id, category) VALUES ('SKO-0020', 'Company Courses')")

        # ID-mapped rollback preserves Training vs Skill Development and keeps SKO-0020 untouched
        conn.execute("UPDATE opportunities SET category = 'Skill Development' WHERE opportunity_id IN ('SKO-0007') AND category = 'Company Courses'")
        conn.execute("UPDATE opportunities SET category = 'Training' WHERE opportunity_id IN ('SKO-0014') AND category = 'Company Courses'")
        conn.execute("UPDATE opportunities SET category = 'Internship' WHERE opportunity_id IN ('SKO-0001') AND category = 'Internships'")
        conn.execute("UPDATE opportunities SET category = 'Hackathon' WHERE opportunity_id IN ('SKO-0006') AND category = 'Hackathons'")

        rows = dict(conn.execute("SELECT opportunity_id, category FROM opportunities").fetchall())
        assert rows["SKO-0007"] == "Skill Development"
        assert rows["SKO-0014"] == "Training"
        assert rows["SKO-0001"] == "Internship"
        assert rows["SKO-0006"] == "Hackathon"
        assert rows["SKO-0020"] == "Company Courses"
        conn.close()
    finally:
        if os.path.exists(temp_db):
            os.remove(temp_db)


def test_prepared_sql_phase4_1_safety_rules():
    with open(os.path.join(PREP_DIR, "01_schema_constraints_and_indexes.sql"), "r", encoding="utf-8") as f:
        sql_01 = f.read()
    assert "BEGIN;" in sql_01 and "COMMIT;" in sql_01
    assert "fk_registrations_opportunity" in sql_01
    assert "ON DELETE RESTRICT" in sql_01
    assert "n.nspname = 'public'" in sql_01
    assert "t.relname = 'registrations'" in sql_01
    assert "idx_registrations_user_id" not in sql_01
    assert "idx_saved_opportunities_user_id" not in sql_01
    for idx in ("idx_achievements_user_id", "idx_sessions_user_id", "idx_notifications_audience_read", "idx_sources_tier"):
        assert idx in sql_01

    with open(os.path.join(PREP_DIR, "03_rollback.sql"), "r", encoding="utf-8") as f:
        sql_03 = f.read()
    assert "BEGIN;" in sql_03 and "COMMIT;" in sql_03
    assert "SKO-0014" in sql_03 and "'Training'" in sql_03
    assert "idx_registrations_user_id" not in sql_03
    assert "idx_saved_opportunities_user_id" not in sql_03


def test_backend_category_alias_and_export_compatibility():
    assert "Company Courses" in _expand_category_filter("Skill Development")
    assert "Skill Development" in _expand_category_filter("Company Courses")
    assert "Training" in _expand_category_filter("Company Courses")
    assert "Internships" in _expand_category_filter("Internship")
    assert "Events" in _expand_category_filter("Event")
    assert "Hackathons" in _expand_category_filter("Hackathon")

    with tempfile.NamedTemporaryFile(suffix=".db", delete=False) as tf:
        temp_db = tf.name

    orig_db_path = db_mod.DB_PATH
    orig_force = os.environ.get("SKILL_ORBIT_FORCE_SQLITE")
    try:
        os.environ["SKILL_ORBIT_FORCE_SQLITE"] = "1"
        db_mod.DB_PATH = temp_db
        db_mod.init_db()
        conn = sqlite3.connect(temp_db)
        try:
            for idx, (oid, cat) in enumerate(
                [
                    ("CAN-1", "Company Courses"),
                    ("CAN-2", "Internships"),
                    ("CAN-3", "Events"),
                    ("CAN-4", "Hackathons"),
                ],
                start=1,
            ):
                conn.execute(
                    """
                    INSERT INTO opportunities (
                        opportunity_id, title, organization, company_tier, category,
                        short_description, detailed_description, official_registration_url,
                        source_url, verification_date, status, verification_status, approval_status,
                        content_hash, created_at, updated_at
                    ) VALUES (?, ?, 'Google', 'Tier 1', ?, 'Desc', 'Detail', 'https://google.com', 'https://google.com', '2026-12-16', 'Open', 'Verified', 'Approved', ?, '2026-12-16T00:00:00Z', '2026-12-16T00:00:00Z')
                    """,
                    (oid, f"Title {idx}", cat, f"hash-{idx}"),
                )
            conn.commit()
        finally:
            conn.close()

        client = TestClient(app)
        # Canonical and legacy query params return frontend-compatible category labels
        for q_param, expected_out in [
            ("Company Courses", "Skill Development"),
            ("Skill Development", "Skill Development"),
            ("Training", "Skill Development"),
            ("Internships", "Internship"),
            ("Internship", "Internship"),
            ("Events", "Event"),
            ("Event", "Event"),
            ("Hackathons", "Hackathon"),
            ("Hackathon", "Hackathon"),
        ]:
            resp = client.get(f"/api/opportunities?category={q_param}")
            assert resp.status_code == 200
            items = resp.json()
            assert len(items) == 1
            assert items[0]["category"] == expected_out

            exp_json = client.get(f"/api/export/json?category={q_param}")
            assert exp_json.status_code == 200
            assert len(exp_json.json()) == 1
            assert exp_json.json()[0]["category"] == expected_out

            exp_csv = client.get(f"/api/export/csv?category={q_param}")
            assert exp_csv.status_code == 200
            assert expected_out in exp_csv.text
    finally:
        db_mod.DB_PATH = orig_db_path
        if orig_force is None:
            os.environ.pop("SKILL_ORBIT_FORCE_SQLITE", None)
        else:
            os.environ["SKILL_ORBIT_FORCE_SQLITE"] = orig_force
        if os.path.exists(temp_db):
            os.remove(temp_db)

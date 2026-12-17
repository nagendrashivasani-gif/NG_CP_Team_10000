"""Idempotent SQLite -> Supabase PostgreSQL migration script.

Usage:
  1. Ensure D:\\NewProject\\backend\\.env has DATABASE_URL set to your Supabase PostgreSQL URI.
  2. Run: .\\.venv\\Scripts\\python.exe scripts\\migrate_sqlite_to_supabase.py
"""

import os
import sqlite3
import sys

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from app.database import DB_PATH, db_session, is_postgres

TABLES_WITH_SERIAL_ID = [
    ("users", "email"),
    ("source_registry", "name"),
    ("opportunities", "opportunity_id"),
    ("discovery_run_logs", "id"),
    ("notifications", "id"),
    ("achievements", "id"),
    ("registrations", "id"),
    ("saved_opportunities", "id"),
    ("otp_codes", "id"),
]


def migrate() -> None:
    if not is_postgres():
        print("ERROR: DATABASE_URL is not set to a PostgreSQL/Supabase URI in .env.", flush=True)
        sys.exit(1)

    if not os.path.exists(DB_PATH):
        print(f"ERROR: Source SQLite database not found at {DB_PATH}", flush=True)
        sys.exit(1)

    src = sqlite3.connect(DB_PATH)
    src.row_factory = sqlite3.Row

    schema_path = os.path.abspath(
        os.path.join(os.path.dirname(__file__), "..", "app", "migrations", "supabase_schema.sql")
    )

    with db_session() as pg:
        with open(schema_path, "r", encoding="utf-8") as f:
            pg.executescript(f.read())
        print("Schema verified on Supabase.", flush=True)

        for table, conflict_col in TABLES_WITH_SERIAL_ID:
            rows = src.execute(f"SELECT * FROM {table}").fetchall()
            if not rows:
                print(f"Skipping {table}: 0 rows", flush=True)
                continue

            cols = list(rows[0].keys())
            cols_sql = ", ".join(cols)
            placeholders = ", ".join(["?"] * len(cols))
            sql = (
                f"INSERT INTO {table} ({cols_sql}) OVERRIDING SYSTEM VALUE "
                f"VALUES ({placeholders}) ON CONFLICT ({conflict_col}) DO NOTHING"
            )
            for row in rows:
                pg.execute(sql, tuple(row[c] for c in cols))

            pg.execute(
                f"SELECT setval(pg_get_serial_sequence('{table}', 'id'), COALESCE((SELECT MAX(id) FROM {table}), 1), true)"
            )
            print(f"Migrated {len(rows)} rows into {table}", flush=True)

        sessions = src.execute("SELECT * FROM sessions").fetchall()
        for s in sessions:
            pg.execute(
                "INSERT INTO sessions (token, user_id, expires_at, created_at) VALUES (?, ?, ?, ?) ON CONFLICT (token) DO NOTHING",
                (s["token"], s["user_id"], s["expires_at"], s["created_at"]),
            )
        print(f"Migrated {len(sessions)} rows into sessions", flush=True)

    src.close()
    print("Migration to Supabase PostgreSQL completed cleanly.", flush=True)


if __name__ == "__main__":
    migrate()

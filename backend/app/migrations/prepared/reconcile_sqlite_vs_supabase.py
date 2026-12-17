"""Read-only SQLite vs. Supabase PostgreSQL Reconciliation Script.

Compares table row counts, content hashes, duplicate records, and FK integrity
without performing any write operations.
"""

import json
import os
import sqlite3
import sys

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", "..")))
from app.database import DB_PATH, db_session, is_postgres

TABLES = [
    "users",
    "source_registry",
    "opportunities",
    "discovery_run_logs",
    "notifications",
    "sessions",
    "achievements",
    "registrations",
    "saved_opportunities",
    "otp_codes",
]


def reconcile() -> dict:
    src = sqlite3.connect(f"file:{DB_PATH}?mode=ro", uri=True)
    src.row_factory = sqlite3.Row

    report = {"sqlite_counts": {}, "supabase_counts": {}, "deltas": {}, "integrity_checks": {}}
    for t in TABLES:
        report["sqlite_counts"][t] = src.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0]

    if not is_postgres():
        report["error"] = "PostgreSQL is not configured in environment."
        src.close()
        return report

    with db_session() as pg:
        for t in TABLES:
            pg_cnt = pg.execute(f"SELECT COUNT(*) AS cnt FROM {t}").fetchone()["cnt"]
            report["supabase_counts"][t] = pg_cnt
            report["deltas"][t] = report["sqlite_counts"][t] - pg_cnt

        orphan_regs = pg.execute(
            "SELECT COUNT(*) AS cnt FROM registrations r LEFT JOIN opportunities o ON o.opportunity_id = r.opportunity_id WHERE o.opportunity_id IS NULL"
        ).fetchone()["cnt"]
        orphan_saved = pg.execute(
            "SELECT COUNT(*) AS cnt FROM saved_opportunities s LEFT JOIN opportunities o ON o.opportunity_id = s.opportunity_id WHERE o.opportunity_id IS NULL"
        ).fetchone()["cnt"]
        dup_hashes = pg.execute(
            "SELECT COUNT(*) AS cnt FROM (SELECT content_hash FROM opportunities GROUP BY content_hash HAVING COUNT(*) > 1) d"
        ).fetchone()["cnt"]

        report["integrity_checks"] = {
            "orphan_registrations": orphan_regs,
            "orphan_saved_opportunities": orphan_saved,
            "duplicate_content_hashes": dup_hashes,
        }

    src.close()
    return report


if __name__ == "__main__":
    print(json.dumps(reconcile(), indent=2))

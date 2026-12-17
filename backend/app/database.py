import os
import queue
import sqlite3
import ssl
import threading
from contextlib import contextmanager
from typing import Any, Dict, Generator, Iterable, Optional
from urllib.parse import unquote, urlparse

from dotenv import load_dotenv

load_dotenv()

DB_PATH = os.getenv(
    "SKILL_ORBIT_DB_PATH",
    os.path.join(os.path.dirname(__file__), "..", "skill_orbit.db"),
)


def get_pg_config() -> Optional[Dict[str, Any]]:
    """Build PostgreSQL connection config from DATABASE_URL or SUPABASE_DB_* env vars.

    Returns None when no PostgreSQL configuration is present (falling back to SQLite).
    Raises ValueError on malformed configuration.
    """
    if os.getenv("SKILL_ORBIT_FORCE_SQLITE") == "1":
        return None
    db_url = (os.getenv("DATABASE_URL") or os.getenv("SUPABASE_DB_URL") or "").strip()
    timeout = int(os.getenv("DB_CONNECT_TIMEOUT", "15"))

    if db_url:
        if not (db_url.startswith("postgres://") or db_url.startswith("postgresql://")):
            raise ValueError("Invalid DATABASE_URL scheme; expected postgresql:// or postgres://")
        parsed = urlparse(db_url)
        if not parsed.hostname:
            raise ValueError("Invalid DATABASE_URL: missing database host.")
        port = parsed.port or 5432
        sslmode = "verify-full" if "sslmode=verify-full" in db_url else "require"
        return {
            "host": parsed.hostname,
            "port": port,
            "database": (parsed.path or "/postgres").lstrip("/") or "postgres",
            "user": unquote(parsed.username or "postgres"),
            "password": unquote(parsed.password or ""),
            "sslmode": sslmode,
            "timeout": timeout,
        }

    host = (os.getenv("SUPABASE_DB_HOST") or "").strip()
    user = (os.getenv("SUPABASE_DB_USER") or "").strip()
    password = os.getenv("SUPABASE_DB_PASSWORD") or ""
    if not host and not user and not password:
        return None

    if not host or not user or not password:
        raise ValueError(
            "Incomplete Supabase configuration: SUPABASE_DB_HOST, SUPABASE_DB_USER, and SUPABASE_DB_PASSWORD are all required."
        )

    port_raw = (os.getenv("SUPABASE_DB_PORT") or "5432").strip()
    try:
        port = int(port_raw)
    except ValueError as exc:
        raise ValueError(f"Invalid SUPABASE_DB_PORT: {port_raw!r}") from exc

    return {
        "host": host,
        "port": port,
        "database": (os.getenv("SUPABASE_DB_NAME") or "postgres").strip(),
        "user": user,
        "password": password,
        "sslmode": (os.getenv("SUPABASE_DB_SSLMODE") or "require").strip().lower(),
        "timeout": timeout,
    }


def is_postgres() -> bool:
    try:
        return get_pg_config() is not None
    except ValueError:
        return True


def _translate_qmarks_to_percent_s(sql: str) -> str:
    """Replace ? placeholders with %s outside single-quoted string literals."""
    out: list[str] = []
    in_quote = False
    i = 0
    while i < len(sql):
        ch = sql[i]
        if ch == "'":
            in_quote = not in_quote
            out.append(ch)
        elif ch == "?" and not in_quote:
            out.append("%s")
        else:
            out.append(ch)
        i += 1
    return "".join(out)


class DictCursorWrapper:
    """Normalizes pg8000 cursor rows into dict objects matching sqlite3.Row access."""

    def __init__(self, cursor: Any):
        self._cursor = cursor

    @property
    def lastrowid(self) -> Optional[int]:
        return getattr(self._cursor, "lastrowid", None)

    def _to_dict(self, row: Any) -> Optional[dict]:
        if row is None:
            return None
        if isinstance(row, dict):
            return row
        cols = [d[0] for d in (self._cursor.description or [])]
        return dict(zip(cols, row))

    def fetchone(self) -> Any:
        return self._to_dict(self._cursor.fetchone())

    def fetchall(self) -> list:
        return [self._to_dict(r) for r in self._cursor.fetchall()]


class PgConnectionWrapper:
    """Thin wrapper around pg8000 connection providing sqlite3-compatible .execute()."""

    def __init__(self, raw_conn: Any, pool: Optional["PgConnectionPool"] = None):
        self._conn = raw_conn
        self._pool = pool
        self.is_postgres = True

    def execute(self, sql: str, params: Iterable[Any] = ()) -> DictCursorWrapper:
        cur = self._conn.cursor()
        pg_sql = _translate_qmarks_to_percent_s(sql)
        cur.execute(pg_sql, tuple(params) if params else ())
        return DictCursorWrapper(cur)

    def executescript(self, script: str) -> None:
        cur = self._conn.cursor()
        for stmt in script.split(";"):
            cleaned = stmt.strip()
            if cleaned:
                cur.execute(cleaned)

    def commit(self) -> None:
        self._conn.commit()

    def rollback(self) -> None:
        self._conn.rollback()

    def close_raw(self) -> None:
        try:
            self._conn.close()
        except Exception:
            pass

    def close(self) -> None:
        if self._pool is not None:
            self._pool.release(self)
        else:
            self.close_raw()


def _build_ssl_context(sslmode: str) -> Optional[ssl.SSLContext]:
    if sslmode == "disable":
        return None
    ca_cert = (os.getenv("SUPABASE_CA_CERT") or "").strip()
    if ca_cert and os.path.exists(ca_cert):
        return ssl.create_default_context(cafile=ca_cert)
    if sslmode == "verify-full":
        return ssl.create_default_context()
    # Matches PostgreSQL sslmode=require for Supabase Session Pooler
    ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
    ctx.check_hostname = False
    ctx.verify_mode = ssl.CERT_NONE
    return ctx


def _create_pg_connection(pool: Optional["PgConnectionPool"] = None) -> PgConnectionWrapper:
    import pg8000.dbapi

    cfg = get_pg_config()
    if cfg is None:
        raise RuntimeError("PostgreSQL configuration is missing.")

    ssl_ctx = _build_ssl_context(cfg["sslmode"])
    try:
        raw = pg8000.dbapi.connect(
            user=cfg["user"],
            password=cfg["password"],
            host=cfg["host"],
            port=cfg["port"],
            database=cfg["database"],
            ssl_context=ssl_ctx,
            timeout=cfg["timeout"],
        )
        return PgConnectionWrapper(raw, pool=pool)
    except Exception as exc:
        raise RuntimeError(f"Failed to connect to Supabase PostgreSQL ({type(exc).__name__}).") from exc


class PgConnectionPool:
    """Thread-safe connection pool for pg8000 PostgreSQL connections."""

    def __init__(self, max_size: int = 10):
        self.max_size = max_size
        self._pool: queue.LifoQueue[PgConnectionWrapper] = queue.LifoQueue(maxsize=max_size)
        self._lock = threading.Lock()
        self._closed = False

    def acquire(self) -> PgConnectionWrapper:
        with self._lock:
            self._closed = False
        while not self._pool.empty():
            try:
                conn = self._pool.get_nowait()
                conn.execute("SELECT 1").fetchone()
                return conn
            except Exception:
                conn.close_raw()
        return _create_pg_connection(pool=self)

    def release(self, conn: PgConnectionWrapper) -> None:
        if self._closed:
            conn.close_raw()
            return
        try:
            conn.rollback()
            self._pool.put_nowait(conn)
        except Exception:
            conn.close_raw()

    def close_all(self) -> None:
        with self._lock:
            self._closed = True
        while not self._pool.empty():
            try:
                conn = self._pool.get_nowait()
                conn.close_raw()
            except Exception:
                break


_pg_pool: Optional[PgConnectionPool] = None
_pool_lock = threading.Lock()


def get_pg_pool() -> PgConnectionPool:
    global _pg_pool
    with _pool_lock:
        if _pg_pool is None:
            max_size = int(os.getenv("DB_POOL_MAX_SIZE", "10"))
            _pg_pool = PgConnectionPool(max_size=max_size)
        return _pg_pool


def close_pool() -> None:
    global _pg_pool
    with _pool_lock:
        if _pg_pool is not None:
            _pg_pool.close_all()
            _pg_pool = None


def get_connection() -> Any:
    cfg = get_pg_config()
    if cfg is not None:
        return get_pg_pool().acquire()
    conn = sqlite3.connect(DB_PATH, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    return conn


def insert_and_get_id(conn: Any, sql: str, params: Iterable[Any] = ()) -> int:
    """Execute an INSERT statement and return the new row id on both SQLite and PostgreSQL."""
    if getattr(conn, "is_postgres", False):
        row = conn.execute(f"{sql.rstrip().rstrip(';')} RETURNING id", params).fetchone()
        return int(row["id"])
    cur = conn.execute(sql, params)
    return int(cur.lastrowid)


def get_db() -> Generator[Any, None, None]:
    conn = get_connection()
    try:
        yield conn
    finally:
        conn.close()


@contextmanager
def db_session() -> Generator[Any, None, None]:
    conn = get_connection()
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def check_db_health() -> Dict[str, Any]:
    """Read-only database connectivity check safe for /api/health (never exposes secrets)."""
    try:
        cfg = get_pg_config()
    except ValueError as exc:
        return {
            "provider": "Supabase PostgreSQL",
            "connected": False,
            "ssl_enabled": False,
            "pool_available": False,
            "error": str(exc),
        }

    if cfg is None:
        try:
            with db_session() as conn:
                row = conn.execute("SELECT sqlite_version() AS db_version").fetchone()
            return {
                "provider": "SQLite",
                "connected": True,
                "ssl_enabled": False,
                "pool_available": False,
                "database": os.path.basename(DB_PATH),
                "version": row["db_version"],
            }
        except Exception as exc:
            return {
                "provider": "SQLite",
                "connected": False,
                "ssl_enabled": False,
                "pool_available": False,
                "error": type(exc).__name__,
            }

    try:
        with db_session() as conn:
            row = conn.execute(
                "SELECT current_database() AS db_name, current_user AS db_user, version() AS db_version"
            ).fetchone()
        return {
            "provider": "Supabase PostgreSQL",
            "connected": True,
            "ssl_enabled": cfg["sslmode"] != "disable",
            "pool_available": _pg_pool is not None,
            "database": row["db_name"],
            "user": row["db_user"],
            "version": str(row["db_version"]).split(",")[0],
        }
    except Exception as exc:
        return {
            "provider": "Supabase PostgreSQL",
            "connected": False,
            "ssl_enabled": cfg["sslmode"] != "disable",
            "pool_available": _pg_pool is not None,
            "error": str(exc),
        }


def _ensure_column(conn: Any, table: str, col: str, definition: str) -> None:
    if getattr(conn, "is_postgres", False):
        row = conn.execute(
            "SELECT column_name FROM information_schema.columns WHERE table_name = ? AND column_name = ?",
            (table, col),
        ).fetchone()
        if not row:
            conn.execute(f"ALTER TABLE {table} ADD COLUMN {col} {definition}")
    else:
        cols = [r["name"] for r in conn.execute(f"PRAGMA table_info({table})").fetchall()]
        if col not in cols:
            conn.execute(f"ALTER TABLE {table} ADD COLUMN {col} {definition}")


def init_db() -> None:
    """Create Skill Orbit tables if they do not exist and apply safe column migrations."""
    with db_session() as conn:
        if getattr(conn, "is_postgres", False):
            schema_path = os.path.join(os.path.dirname(__file__), "migrations", "supabase_schema.sql")
            with open(schema_path, "r", encoding="utf-8") as f:
                conn.executescript(f.read())
        else:
            conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS opportunities (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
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

                CREATE TABLE IF NOT EXISTS source_registry (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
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
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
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
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    audience TEXT NOT NULL DEFAULT 'admin',
                    alert_type TEXT NOT NULL,
                    title TEXT NOT NULL,
                    message TEXT NOT NULL,
                    opportunity_id TEXT,
                    is_read INTEGER NOT NULL DEFAULT 0,
                    created_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS users (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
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
                    user_id INTEGER NOT NULL,
                    expires_at TEXT NOT NULL,
                    created_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS achievements (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    user_id INTEGER NOT NULL,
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
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    user_id INTEGER NOT NULL,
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
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    user_id INTEGER NOT NULL,
                    opportunity_id TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    UNIQUE(user_id, opportunity_id)
                );

                CREATE TABLE IF NOT EXISTS otp_codes (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    user_id INTEGER,
                    target TEXT NOT NULL,
                    otp_code TEXT NOT NULL,
                    purpose TEXT NOT NULL,
                    expires_at TEXT NOT NULL,
                    used INTEGER NOT NULL DEFAULT 0,
                    created_at TEXT NOT NULL
                );
                """
            )

        _ensure_column(conn, "opportunities", "company_logo_url", "TEXT NOT NULL DEFAULT ''")
        _ensure_column(conn, "opportunities", "poster_url", "TEXT NOT NULL DEFAULT ''")
        _ensure_column(conn, "opportunities", "whatsapp_group_url", "TEXT NOT NULL DEFAULT ''")
        _ensure_column(conn, "opportunities", "is_featured", "INTEGER NOT NULL DEFAULT 0")
        _ensure_column(conn, "users", "bio", "TEXT NOT NULL DEFAULT ''")
        _ensure_column(conn, "users", "role", "TEXT NOT NULL DEFAULT 'student'")

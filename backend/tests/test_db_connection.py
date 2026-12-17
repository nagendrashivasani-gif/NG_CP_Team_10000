from unittest.mock import MagicMock, patch
from fastapi.testclient import TestClient
import pytest

from app import database
from app.main import app


def test_config_loading_from_individual_supabase_vars(monkeypatch):
    monkeypatch.delenv("SKILL_ORBIT_FORCE_SQLITE", raising=False)
    monkeypatch.delenv("DATABASE_URL", raising=False)
    monkeypatch.delenv("SUPABASE_DB_URL", raising=False)
    monkeypatch.setenv("SUPABASE_DB_HOST", "aws-0-ap-south-1.pooler.supabase.com")
    monkeypatch.setenv("SUPABASE_DB_PORT", "5432")
    monkeypatch.setenv("SUPABASE_DB_NAME", "postgres")
    monkeypatch.setenv("SUPABASE_DB_USER", "postgres.demo")
    monkeypatch.setenv("SUPABASE_DB_PASSWORD", "secret_pw")
    monkeypatch.setenv("SUPABASE_DB_SSLMODE", "require")

    cfg = database.get_pg_config()
    assert cfg is not None
    assert cfg["host"] == "aws-0-ap-south-1.pooler.supabase.com"
    assert cfg["port"] == 5432
    assert cfg["database"] == "postgres"
    assert cfg["user"] == "postgres.demo"
    assert cfg["sslmode"] == "require"


def test_missing_env_vars_falls_back_to_sqlite(monkeypatch):
    for key in (
        "DATABASE_URL",
        "SUPABASE_DB_URL",
        "SUPABASE_DB_HOST",
        "SUPABASE_DB_USER",
        "SUPABASE_DB_PASSWORD",
    ):
        monkeypatch.delenv(key, raising=False)

    assert database.get_pg_config() is None
    assert database.is_postgres() is False


def test_invalid_connection_configuration(monkeypatch):
    monkeypatch.delenv("SKILL_ORBIT_FORCE_SQLITE", raising=False)
    monkeypatch.setenv("DATABASE_URL", "mysql://user:pw@localhost:3306/db")
    with pytest.raises(ValueError, match="Invalid DATABASE_URL scheme"):
        database.get_pg_config()

    monkeypatch.delenv("DATABASE_URL", raising=False)
    monkeypatch.setenv("SUPABASE_DB_HOST", "db.example.com")
    monkeypatch.setenv("SUPABASE_DB_USER", "postgres")
    monkeypatch.delenv("SUPABASE_DB_PASSWORD", raising=False)
    with pytest.raises(ValueError, match="Incomplete Supabase configuration"):
        database.get_pg_config()


def test_postgres_connection_success_and_pool_lifecycle(monkeypatch):
    monkeypatch.delenv("SKILL_ORBIT_FORCE_SQLITE", raising=False)
    monkeypatch.setenv("DATABASE_URL", "postgresql://postgres.ref:secret@pooler.supabase.com:5432/postgres")
    database.close_pool()

    mock_cursor = MagicMock()
    mock_cursor.description = [("db_name",), ("db_user",), ("db_version",)]
    mock_cursor.fetchone.return_value = ("postgres", "postgres.ref", "PostgreSQL 15.8")

    mock_raw_conn = MagicMock()
    mock_raw_conn.cursor.return_value = mock_cursor

    with patch("pg8000.dbapi.connect", return_value=mock_raw_conn) as mock_connect:
        health = database.check_db_health()
        assert health["connected"] is True
        assert health["provider"] == "Supabase PostgreSQL"
        assert health["ssl_enabled"] is True
        assert health["database"] == "postgres"
        assert health["user"] == "postgres.ref"
        assert "secret" not in str(health)

        # Second borrow should reuse the pooled connection instead of calling connect() again
        health2 = database.check_db_health()
        assert health2["connected"] is True
        assert mock_connect.call_count == 1

        database.close_pool()
        assert mock_raw_conn.close.called


def test_postgres_connection_failure_does_not_leak_secrets(monkeypatch):
    monkeypatch.delenv("SKILL_ORBIT_FORCE_SQLITE", raising=False)
    monkeypatch.setenv("DATABASE_URL", "postgresql://postgres.ref:TopSecret99@pooler.supabase.com:5432/postgres")
    database.close_pool()

    with patch("pg8000.dbapi.connect", side_effect=OSError("Connection timed out")):
        health = database.check_db_health()
        assert health["connected"] is False
        assert health["provider"] == "Supabase PostgreSQL"
        assert "TopSecret99" not in str(health)


def test_health_api_response_with_mocked_db():
    mock_health = {
        "provider": "Supabase PostgreSQL",
        "connected": True,
        "ssl_enabled": True,
        "pool_available": True,
        "database": "postgres",
        "user": "postgres.ref",
        "version": "PostgreSQL 15.8",
    }
    with patch("app.main.check_db_health", return_value=mock_health):
        with TestClient(app) as client:
            res = client.get("/api/health")
            assert res.status_code == 200
            body = res.json()
            assert body["status"] == "ok"
            assert body["service"] == "skill-orbit-api"
            assert body["database"]["provider"] == "Supabase PostgreSQL"
            assert body["database"]["connected"] is True
            assert "password" not in body["database"]

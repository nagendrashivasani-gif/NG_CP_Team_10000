import os
import tempfile
import httpx
import pytest

import app.database as db_mod
from app.engine import crawler, verifier
from app.integrations.base_client import BaseSourceClient


def _mock_dns_public(monkeypatch):
    monkeypatch.setattr(
        verifier.socket,
        "getaddrinfo",
        lambda host, port: [(2, 1, 6, "", ("93.184.216.34", 0))],
    )


def _install_mock_httpx(monkeypatch, handler):
    requested_urls = []

    class MockClient:
        def __init__(self, *args, **kwargs):
            assert kwargs.get("follow_redirects") is False

        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def get(self, url):
            requested_urls.append(url)
            return handler(url)

    monkeypatch.setattr(httpx, "Client", MockClient)
    return requested_urls


class _Resp:
    def __init__(self, status_code=200, headers=None, text="ok"):
        self.status_code = status_code
        self.headers = headers or {}
        self.text = text

    def raise_for_status(self):
        if self.status_code >= 400:
            raise httpx.HTTPStatusError("err", request=None, response=None)


def test_safe_public_and_relative_redirects_accepted(monkeypatch):
    _mock_dns_public(monkeypatch)

    def handler(url):
        if url == "https://example.com/start":
            return _Resp(302, {"location": "/v2/feed.xml"})
        if url == "https://example.com/v2/feed.xml":
            return _Resp(301, {"location": "https://cdn.example.com/final.xml"})
        return _Resp(200, text="final-body")

    reqs = _install_mock_httpx(monkeypatch, handler)
    client = BaseSourceClient()
    assert client.fetch_text("https://example.com/start") == "final-body"
    assert reqs == [
        "https://example.com/start",
        "https://example.com/v2/feed.xml",
        "https://cdn.example.com/final.xml",
    ]


@pytest.mark.parametrize(
    "bad_target",
    [
        "http://localhost:8000/secret",
        "http://127.0.0.1:8000/secret",
        "http://10.0.0.5/internal",
        "http://192.168.1.10/router",
        "http://[::1]:8000/secret",
        "http://169.254.169.254/latest/meta-data/",
        "file:///etc/passwd",
    ],
)
def test_unsafe_redirects_rejected_before_next_request(monkeypatch, bad_target):
    _mock_dns_public(monkeypatch)

    def handler(url):
        if url == "https://example.com/start":
            return _Resp(302, {"location": bad_target})
        raise AssertionError(f"Unsafe destination was fetched: {url}")

    reqs = _install_mock_httpx(monkeypatch, handler)
    client = BaseSourceClient()
    with pytest.raises(ValueError, match="Blocked redirect"):
        client.fetch_text("https://example.com/start")
    assert reqs == ["https://example.com/start"]


def test_redirect_loop_detected(monkeypatch):
    _mock_dns_public(monkeypatch)

    def handler(url):
        if url == "https://example.com/a":
            return _Resp(302, {"location": "https://example.com/b"})
        if url == "https://example.com/b":
            return _Resp(302, {"location": "https://example.com/a"})
        return _Resp(200)

    _install_mock_httpx(monkeypatch, handler)
    with pytest.raises(ValueError, match="Redirect loop detected"):
        verifier.safe_http_get("https://example.com/a")


def test_max_redirect_hops_enforced(monkeypatch):
    _mock_dns_public(monkeypatch)

    def handler(url):
        hop_num = int(url.rsplit("/", 1)[-1])
        return _Resp(302, {"location": f"https://example.com/{hop_num + 1}"})

    reqs = _install_mock_httpx(monkeypatch, handler)
    with pytest.raises(ValueError, match="Exceeded maximum redirects"):
        verifier.safe_http_get("https://example.com/0", max_redirects=5)
    assert len(reqs) == 6  # initial + 5 hops


def test_crawler_blocks_unsafe_redirect_and_records_status(monkeypatch):
    _mock_dns_public(monkeypatch)

    def handler(url):
        if url.endswith("/robots.txt"):
            return _Resp(200, text="User-agent: *\nAllow: /")
        if url == "https://example.com/portal":
            return _Resp(302, {"location": "http://169.254.169.254/latest/meta-data/"})
        raise AssertionError(f"Unsafe destination fetched by crawler: {url}")

    reqs = _install_mock_httpx(monkeypatch, handler)

    with tempfile.NamedTemporaryFile(suffix=".db", delete=False) as tf:
        temp_db = tf.name

    orig_db_path = db_mod.DB_PATH
    orig_force = os.environ.get("SKILL_ORBIT_FORCE_SQLITE")
    try:
        os.environ["SKILL_ORBIT_FORCE_SQLITE"] = "1"
        db_mod.DB_PATH = temp_db
        db_mod.init_db()
        with db_mod.db_session() as conn:
            conn.execute(
                "INSERT INTO source_registry (name, organization, tier, official_domain, portal_url, monitoring_frequency, is_active) "
                "VALUES ('Test Portal', 'Example', 'Tier 1', 'example.com', 'https://example.com/portal', 'Daily', 1)"
            )
            conn.commit()
            crawler.run_discovery_cycle(conn, crawl_live=True, max_sources=1)
            row = conn.execute("SELECT last_status FROM source_registry WHERE name = 'Test Portal'").fetchone()
            assert row["last_status"].startswith("Error: Blocked redirect")
            assert "http://169.254.169.254/latest/meta-data/" not in reqs
    finally:
        db_mod.DB_PATH = orig_db_path
        if orig_force is None:
            os.environ.pop("SKILL_ORBIT_FORCE_SQLITE", None)
        else:
            os.environ["SKILL_ORBIT_FORCE_SQLITE"] = orig_force
        if os.path.exists(temp_db):
            os.remove(temp_db)

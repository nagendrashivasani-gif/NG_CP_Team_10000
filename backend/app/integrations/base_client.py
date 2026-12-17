"""Base HTTP and RSS/Atom feed client with tenacity retry controls."""

from typing import Any, Dict, List
import feedparser
import httpx
from tenacity import retry, retry_if_exception_type, stop_after_attempt, wait_exponential

from ..engine.verifier import safe_http_get

USER_AGENT = "SkillOrbitBot/1.0 (+https://skillorbit.local/bot)"


class BaseSourceClient:
    """Shared resilient client for authorized official APIs and RSS/Atom feeds."""

    def __init__(self, timeout: float = 10.0) -> None:
        self.timeout = timeout

    @retry(
        stop=stop_after_attempt(3),
        wait=wait_exponential(multiplier=1, min=1, max=4),
        retry=retry_if_exception_type((httpx.TimeoutException, httpx.TransportError)),
        reraise=True,
    )
    def fetch_text(self, url: str) -> str:
        resp = safe_http_get(
            url,
            timeout=self.timeout,
            headers={"User-Agent": USER_AGENT},
            max_redirects=5,
        )
        resp.raise_for_status()
        return resp.text

    @retry(
        stop=stop_after_attempt(3),
        wait=wait_exponential(multiplier=1, min=1, max=4),
        retry=retry_if_exception_type((httpx.TimeoutException, httpx.TransportError)),
        reraise=True,
    )
    def fetch_json(self, url: str) -> Any:
        resp = safe_http_get(
            url,
            timeout=self.timeout,
            headers={"User-Agent": USER_AGENT},
            max_redirects=5,
        )
        resp.raise_for_status()
        return resp.json()

    def fetch_feed_entries(self, feed_url: str) -> List[Dict[str, str]]:
        """Parse an authorized RSS/Atom feed via feedparser."""
        xml_text = self.fetch_text(feed_url)
        parsed = feedparser.parse(xml_text)
        entries: List[Dict[str, str]] = []
        for entry in getattr(parsed, "entries", []):
            title = str(entry.get("title") or "").strip()
            link = str(entry.get("link") or "").strip()
            summary = str(entry.get("summary") or entry.get("description") or "").strip()
            if title and link:
                entries.append({"title": title, "link": link, "summary": summary})
        return entries

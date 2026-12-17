import hashlib
import ipaddress
import re
import socket
from datetime import date, datetime
from typing import Any, Optional, Tuple
from urllib.parse import urljoin, urlparse

import httpx
from bs4 import BeautifulSoup

BLOCKED_THIRD_PARTY_DOMAINS = {
    "t.me",
    "telegram.me",
    "telegram.org",
    "whatsapp.com",
    "chat.whatsapp.com",
    "instagram.com",
    "facebook.com",
    "twitter.com",
    "x.com",
    "linkedin.com",
    "internshala.com",
    "unstop.com",
    "naukri.com",
    "indeed.com",
    "glassdoor.com",
    "medium.com",
    "blogspot.com",
    "wordpress.com",
    "youtube.com",
    "youtu.be",
}

OFFICIAL_GOV_SUFFIXES = (".gov.in", ".nic.in", ".ac.in", ".edu.in", ".res.in")


def normalize_url(url: str) -> str:
    parsed = urlparse(url.strip())
    host = parsed.netloc.lower().lstrip("www.")
    path = parsed.path.rstrip("/")
    return f"{parsed.scheme.lower()}://{host}{path}"


def compute_content_hash(title: str, organization: str, url: str) -> str:
    norm_title = re.sub(r"\s+", " ", title.strip().lower())
    norm_org = re.sub(r"\s+", " ", organization.strip().lower())
    norm_url = normalize_url(url)
    payload = f"{norm_org}|{norm_title}|{norm_url}"
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def extract_host(url: str) -> str:
    return urlparse(url.strip()).netloc.lower().split(":")[0].lstrip("www.")


def is_blocked_third_party(url: str) -> bool:
    host = extract_host(url)
    if not host:
        return True
    for blocked in BLOCKED_THIRD_PARTY_DOMAINS:
        if host == blocked or host.endswith(f".{blocked}"):
            return True
    return False


def match_official_source(url: str, conn: Any) -> Tuple[bool, Optional[str], Optional[str]]:
    host = extract_host(url)
    if not host:
        return False, None, None

    rows = conn.execute(
        "SELECT name, tier, official_domain FROM source_registry WHERE is_active = 1"
    ).fetchall()
    for src in rows:
        dom = src["official_domain"].lower().lstrip("www.")
        if host == dom or host.endswith(f".{dom}"):
            return True, src["name"], src["tier"]

    if any(host.endswith(suffix) for suffix in OFFICIAL_GOV_SUFFIXES):
        return True, f"Official Government/Academic Domain ({host})", "Government"

    return False, None, None


def evaluate_deadline_status(application_deadline: str, current_status: str) -> str:
    """Return updated status based on YYYY-MM-DD deadline (Closing Soon within 7 days)."""
    if not application_deadline or application_deadline == "Not Specified":
        return current_status

    try:
        deadline_date = datetime.strptime(application_deadline.strip()[:10], "%Y-%m-%d").date()
    except ValueError:
        return current_status

    today = date.today()
    days_left = (deadline_date - today).days

    if days_left < 0:
        return "Closed"
    if days_left <= 7:
        return "Closing Soon"
    if current_status in ("Closed", "Closing Soon"):
        return "Open"
    return current_status


def is_safe_public_url(url: str) -> Tuple[bool, str]:
    """Reject non-HTTP(S) schemes and private/loopback/link-local hosts to prevent SSRF."""
    try:
        parsed = urlparse(url.strip())
    except Exception:
        return False, "Invalid URL format."
    if parsed.scheme.lower() not in ("http", "https"):
        return False, "Only http and https URLs are allowed."
    host = (parsed.hostname or "").strip().lower()
    if not host or host in ("localhost", "127.0.0.1", "::1") or host.endswith(".local"):
        return False, "Internal or loopback hosts are not allowed."
    try:
        ip_literal = ipaddress.ip_address(host)
        if (
            ip_literal.is_private
            or ip_literal.is_loopback
            or ip_literal.is_link_local
            or ip_literal.is_reserved
            or ip_literal.is_multicast
        ):
            return False, "Private or internal network addresses are not allowed."
        return True, ""
    except ValueError:
        pass
    try:
        infos = socket.getaddrinfo(host, None)
        for info in infos:
            ip_str = info[4][0]
            ip_obj = ipaddress.ip_address(ip_str)
            if (
                ip_obj.is_private
                or ip_obj.is_loopback
                or ip_obj.is_link_local
                or ip_obj.is_reserved
                or ip_obj.is_multicast
            ):
                return False, "Private or internal network addresses are not allowed."
    except socket.gaierror:
        return True, ""
    except Exception:
        return False, "Unable to validate target host."
    return True, ""


def safe_http_get(
    url: str,
    timeout: float = 10.0,
    headers: Optional[dict] = None,
    max_redirects: int = 5,
) -> httpx.Response:
    """Perform an HTTP GET with manual redirect validation, loop detection, and SSRF protection."""
    safe, reason = is_safe_public_url(url)
    if not safe:
        raise ValueError(f"Unsafe URL blocked: {reason}")

    current_url = url
    visited = {current_url}
    with httpx.Client(follow_redirects=False, timeout=timeout, headers=headers or {}) as client:
        for hop in range(max_redirects + 1):
            resp = client.get(current_url)
            if resp.status_code in (301, 302, 303, 307, 308):
                loc = (resp.headers.get("location") or "").strip()
                if not loc:
                    raise ValueError("Redirect response missing Location header.")
                next_url = urljoin(current_url, loc)
                safe_next, next_reason = is_safe_public_url(next_url)
                if not safe_next:
                    raise ValueError(f"Blocked redirect: {next_reason}")
                if next_url in visited:
                    raise ValueError("Redirect loop detected.")
                if hop >= max_redirects:
                    raise ValueError(f"Exceeded maximum redirects ({max_redirects}).")
                visited.add(next_url)
                current_url = next_url
                continue
            return resp
    raise ValueError(f"Exceeded maximum redirects ({max_redirects}).")


def verify_url_live(url: str, conn: Any, timeout: float = 8.0) -> dict:
    """Verify whether a URL is an official source and optionally check live HTTP reachability."""
    safe_url, ssrf_reason = is_safe_public_url(url)
    if not safe_url:
        return {
            "url": url,
            "is_official": False,
            "is_blocked_third_party": True,
            "matched_source": None,
            "matched_tier": None,
            "reachable": False,
            "http_status": None,
            "page_title": None,
            "meta_description": None,
            "reason": f"Blocked: {ssrf_reason}",
        }

    blocked = is_blocked_third_party(url)
    is_official, matched_source, matched_tier = match_official_source(url, conn)

    if blocked:
        return {
            "url": url,
            "is_official": False,
            "is_blocked_third_party": True,
            "matched_source": None,
            "matched_tier": None,
            "reachable": False,
            "http_status": None,
            "page_title": None,
            "meta_description": None,
            "reason": "Blocked: Third-party aggregator, blog, or social media link is not allowed as a primary source.",
        }

    reachable = False
    http_status = None
    page_title = None
    meta_description = None

    try:
        current_url = url
        with httpx.Client(follow_redirects=False, timeout=timeout, headers={"User-Agent": "SkillOrbitVerifier/1.0"}) as client:
            resp = None
            for _ in range(5):
                resp = client.get(current_url)
                if resp.status_code in (301, 302, 303, 307, 308) and resp.headers.get("location"):
                    next_url = urljoin(current_url, resp.headers["location"])
                    safe_next, ssrf_next_reason = is_safe_public_url(next_url)
                    if not safe_next:
                        return {
                            "url": url,
                            "is_official": False,
                            "is_blocked_third_party": True,
                            "matched_source": None,
                            "matched_tier": None,
                            "reachable": False,
                            "http_status": resp.status_code,
                            "page_title": None,
                            "meta_description": None,
                            "reason": f"Blocked redirect: {ssrf_next_reason}",
                        }
                    if is_blocked_third_party(next_url):
                        return {
                            "url": url,
                            "is_official": False,
                            "is_blocked_third_party": True,
                            "matched_source": None,
                            "matched_tier": None,
                            "reachable": False,
                            "http_status": resp.status_code,
                            "page_title": None,
                            "meta_description": None,
                            "reason": "Blocked: Redirects to a third-party aggregator or social media domain.",
                        }
                    current_url = next_url
                    continue
                break
            if resp is not None:
                http_status = resp.status_code
                reachable = 200 <= resp.status_code < 400
                if reachable and "text/html" in resp.headers.get("content-type", ""):
                    soup = BeautifulSoup(resp.text, "html.parser")
                    if soup.title and soup.title.string:
                        page_title = soup.title.string.strip()[:240]
                    meta = soup.find("meta", attrs={"name": "description"})
                    if meta and meta.get("content"):
                        meta_description = meta["content"].strip()[:400]
    except Exception:
        reachable = False

    if is_official:
        reason = f"Verified official domain ({matched_source})."
    else:
        reason = "Domain not yet in official registry; flagged for manual admin verification."

    return {
        "url": url,
        "is_official": is_official,
        "is_blocked_third_party": False,
        "matched_source": matched_source,
        "matched_tier": matched_tier,
        "reachable": reachable,
        "http_status": http_status,
        "page_title": page_title,
        "meta_description": meta_description,
        "reason": reason,
    }

"""Polite fetcher.

* Checks robots.txt (urllib.robotparser) before every page and every redirect hop.
  4xx robots.txt -> allow all; 5xx / unreachable robots.txt -> crawl nothing on that host.
* Identifies itself as ``competitorspy/1.0`` (no personal info), sends no cookies/credentials.
* Rate-limits per host (max of configured interval and robots ``Crawl-delay``).
* Timeouts and a response-size cap on every request.
* Conditional GET (If-None-Match / If-Modified-Since) so unchanged pages cost a 304.
* Never logs in, never retries with credentials, never bypasses 401/402/403 paywalls.
* A page that shows a bot check (CAPTCHA, "verify you are human") or asks for a sign-in is
  skipped, never worked around.
"""
from __future__ import annotations

import re
import socket
import time
import urllib.error
import urllib.request
import urllib.robotparser
from dataclasses import dataclass
from typing import Callable
from urllib.parse import urljoin, urlparse

USER_AGENT = "competitorspy/1.0"
SKIP_ROBOTS = "skipped: disallowed by robots.txt"
_REDIRECTS = {301, 302, 303, 307, 308}
_RESTRICTED = {401, 402, 403, 407}
_TEXT_TYPES = ("text/html", "application/xhtml+xml", "text/plain")
SKIP_CHALLENGE = "skipped: page shows a bot check; competitorspy does not try to get past it"
SKIP_SIGN_IN = "skipped: page asks for a sign-in; competitorspy does not log in"
# Widget markers and the usual challenge-page phrases. Plain prose such as "we added CAPTCHA
# to our forms" does not match, so a competitor's blog post about bots is still read.
_CHALLENGE_RE = re.compile(
    r"g-recaptcha|h-captcha|hcaptcha\.com|cf-turnstile|cf-challenge|challenges\.cloudflare\.com|"
    r"verify (?:that )?you are (?:a )?human|are you a robot|unusual traffic from your|"
    r"checking your browser before", re.I)
_SIGN_IN_RE = re.compile(
    r"<input[^>]+type=[\"']?password|please (?:log|sign) in to|sign in to continue|login required", re.I)


def gate_reason(html: str) -> str | None:
    """The skip message if this page is a bot check or a sign-in wall, else None."""
    head = html[:200_000]
    if _CHALLENGE_RE.search(head):
        return SKIP_CHALLENGE
    if _SIGN_IN_RE.search(head):
        return SKIP_SIGN_IN
    return None


@dataclass
class FetchResult:
    url: str
    status: str  # ok | not_modified | skipped | error
    http_status: int | None = None
    body: str = ""
    etag: str | None = None
    last_modified: str | None = None
    message: str = ""
    final_url: str | None = None


class RateLimiter:
    """Minimum spacing between request starts, tracked per host (netloc)."""

    def __init__(self, interval: float, monotonic: Callable[[], float] = time.monotonic,
                 sleep: Callable[[float], None] = time.sleep):
        self.interval = interval
        self._monotonic = monotonic
        self._sleep = sleep
        self._last: dict[str, float] = {}

    def wait(self, host: str, extra_delay: float = 0.0) -> None:
        interval = max(self.interval, extra_delay)
        last = self._last.get(host)
        if last is not None:
            remaining = interval - (self._monotonic() - last)
            if remaining > 0:
                self._sleep(remaining)
        self._last[host] = self._monotonic()


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):  # noqa: D401
        return None  # we follow redirects ourselves so each hop is robots-checked


@dataclass
class _Robots:
    parser: urllib.robotparser.RobotFileParser
    crawl_delay: float = 0.0
    skip_message: str = SKIP_ROBOTS


def _parse_crawl_delay(text: str, agent: str) -> float:
    """Crawl-delay for our agent (or '*'). robotparser only accepts integers, so parse it here."""
    groups: list[tuple[list[str], float | None]] = []
    agents: list[str] = []
    delay: float | None = None
    in_rules = False
    for raw in text.splitlines():
        line = raw.split("#", 1)[0].strip()
        if ":" not in line:
            continue
        key, value = (x.strip() for x in line.split(":", 1))
        key = key.lower()
        if key == "user-agent":
            if in_rules:
                groups.append((agents, delay))
                agents, delay, in_rules = [], None, False
            agents.append(value.lower())
        else:
            in_rules = True
            if key == "crawl-delay":
                try:
                    delay = float(value)
                except ValueError:
                    pass
    if agents:
        groups.append((agents, delay))
    token = agent.split("/")[0].lower()
    for wanted in (token, "*"):
        for ags, d in groups:
            if any(a == wanted or (wanted != "*" and a != "*" and a in token) for a in ags):
                return d or 0.0
    return 0.0


class PoliteFetcher:
    def __init__(self, user_agent: str = USER_AGENT, min_interval: float = 1.0, timeout: float = 10.0,
                 max_bytes: int = 2_000_000, use_env_proxy: bool = True,
                 monotonic: Callable[[], float] = time.monotonic,
                 sleep: Callable[[float], None] = time.sleep, max_redirects: int = 5):
        self.user_agent = user_agent
        self.timeout = timeout
        self.max_bytes = max_bytes
        self.max_redirects = max_redirects
        self.rate = RateLimiter(min_interval, monotonic=monotonic, sleep=sleep)
        handlers: list = [_NoRedirect()]
        if not use_env_proxy:
            handlers.append(urllib.request.ProxyHandler({}))
        self._opener = urllib.request.build_opener(*handlers)
        self._robots: dict[str, _Robots] = {}
        self.request_count = 0

    # ----------------------------------------------------------- low level
    def _get(self, url: str, headers: dict[str, str] | None = None):
        host = urlparse(url).netloc
        robots = self._robots.get(host)
        self.rate.wait(host, robots.crawl_delay if robots else 0.0)
        req = urllib.request.Request(url, method="GET", headers={
            "User-Agent": self.user_agent,
            "Accept": "text/html,application/xhtml+xml;q=0.9,text/plain;q=0.8",
            "Accept-Encoding": "identity",
            **(headers or {}),
        })
        self.request_count += 1
        try:
            resp = self._opener.open(req, timeout=self.timeout)
        except urllib.error.HTTPError as e:
            body = e.read(self.max_bytes + 1) if e.fp else b""
            return e.code, e.headers, body
        with resp:
            return resp.status, resp.headers, resp.read(self.max_bytes + 1)

    def _load_robots(self, url: str) -> _Robots:
        p = urlparse(url)
        if p.netloc in self._robots:
            return self._robots[p.netloc]
        rp = urllib.robotparser.RobotFileParser()
        robots_url = f"{p.scheme}://{p.netloc}/robots.txt"
        rp.set_url(robots_url)
        entry = _Robots(rp)
        self._robots[p.netloc] = entry  # register first so _get can see it
        try:
            target = robots_url
            for _ in range(self.max_redirects + 1):
                status, headers, body = self._get(target)
                if status in _REDIRECTS and headers.get("Location"):
                    target = urljoin(target, headers["Location"])
                    continue
                break
            if 200 <= status < 300:
                text = body[: self.max_bytes].decode("utf-8", errors="replace")
                rp.parse(text.splitlines())
                entry.crawl_delay = _parse_crawl_delay(text, self.user_agent)
            elif 400 <= status < 500:
                rp.allow_all = True  # RFC 9309: unavailable robots.txt -> allowed
            else:
                rp.disallow_all = True
                entry.skip_message = f"skipped: robots.txt unavailable (HTTP {status}); not crawling host"
        except (urllib.error.URLError, TimeoutError, socket.timeout, OSError) as e:
            rp.disallow_all = True
            entry.skip_message = f"skipped: robots.txt unreachable ({_reason(e)}); not crawling host"
        return entry

    # ----------------------------------------------------------- public
    def allowed(self, url: str) -> tuple[bool, str]:
        robots = self._load_robots(url)
        if robots.parser.can_fetch(self.user_agent, url):
            return True, ""
        return False, robots.skip_message

    def fetch(self, url: str, etag: str | None = None, last_modified: str | None = None) -> FetchResult:
        if urlparse(url).scheme not in ("http", "https"):
            return FetchResult(url, "error", message=f"unsupported URL scheme: {url}")
        cond = {}
        if etag:
            cond["If-None-Match"] = etag
        if last_modified:
            cond["If-Modified-Since"] = last_modified
        current = url
        for _ in range(self.max_redirects + 1):
            ok, why = self.allowed(current)
            if not ok:
                return FetchResult(url, "skipped", message=why, final_url=current)
            try:
                status, headers, body = self._get(current, cond)
            except (TimeoutError, socket.timeout) as e:
                return FetchResult(url, "error", message=f"timed out after {self.timeout:g}s ({_reason(e)})")
            except urllib.error.URLError as e:
                msg = _reason(e)
                if "timed out" in msg.lower():
                    return FetchResult(url, "error", message=f"timed out after {self.timeout:g}s")
                return FetchResult(url, "error", message=f"network error: {msg}")
            except OSError as e:
                return FetchResult(url, "error", message=f"network error: {e}")

            if status in _REDIRECTS and headers.get("Location"):
                nxt = urljoin(current, headers["Location"])
                if urlparse(nxt).scheme not in ("http", "https"):
                    return FetchResult(url, "error", status, message=f"refusing redirect to {nxt}")
                current = nxt
                continue
            new_etag = headers.get("ETag") if headers else None
            new_lm = headers.get("Last-Modified") if headers else None
            if status == 304:
                return FetchResult(url, "not_modified", 304, etag=new_etag or etag,
                                   last_modified=new_lm or last_modified, final_url=current,
                                   message="not modified (conditional GET)")
            if status in _RESTRICTED:
                return FetchResult(url, "error", status, final_url=current,
                                   message=f"access restricted (HTTP {status}); competitorspy does not "
                                           f"log in and does not bypass paywalls")
            if status == 429:
                return FetchResult(url, "error", status, final_url=current,
                                   message="rate limited by server (HTTP 429); try again next run")
            if not 200 <= status < 300:
                return FetchResult(url, "error", status, final_url=current, message=f"HTTP {status}")
            if len(body) > self.max_bytes:
                return FetchResult(url, "error", status, final_url=current,
                                   message=f"response too large (> {self.max_bytes} bytes)")
            ctype = (headers.get("Content-Type") or "text/html").split(";")[0].strip().lower()
            if ctype not in _TEXT_TYPES:
                return FetchResult(url, "error", status, final_url=current,
                                   message=f"unsupported content type {ctype}")
            charset = headers.get_content_charset() or "utf-8"
            try:
                text = body.decode(charset, errors="replace")
            except LookupError:
                text = body.decode("utf-8", errors="replace")
            gate = gate_reason(text)
            if gate:
                return FetchResult(url, "skipped", status, final_url=current, message=gate)
            return FetchResult(url, "ok", status, text, new_etag, new_lm, final_url=current)
        return FetchResult(url, "error", message="too many redirects")


def _reason(e: BaseException) -> str:
    r = getattr(e, "reason", None)
    return str(r if r is not None else e) or e.__class__.__name__

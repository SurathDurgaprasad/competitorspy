"""Polite fetching of competitors' public pages.

Rules the fetcher enforces, in this order:
1. Only hosts the client registered as a competitor may be read.
2. robots.txt is read first and obeyed (our own agent name, then *), including Crawl-delay.
3. At least `min_delay` seconds between two requests to one host (or Crawl-delay if longer).
4. A CAPTCHA, bot check or sign-in form stops the read. We never try to get past one.
5. Any HTTP error is reported, not retried in a loop.
"""
from __future__ import annotations

import re
import time
import urllib.error
import urllib.request
import urllib.robotparser
from pathlib import Path
from urllib.parse import urlparse

USER_AGENT = "CompetitorSpyBot/0.1 (+https://competitorspy.example/bot; set a real contact before go-live)"
AGENT_TOKEN = "CompetitorSpyBot"

CHALLENGE_RE = re.compile(r"g-recaptcha|hcaptcha|cf-challenge|cf-turnstile|captcha|verify you are human|"
                          r"are you a robot|unusual traffic|access denied", re.I)
SIGN_IN_RE = re.compile(r'type=["\']?password|please (?:log|sign) in|sign in to continue|login required', re.I)


class FetchBlocked(RuntimeError):
    def __init__(self, reason: str, message: str):
        super().__init__(message)
        self.reason = reason


class UrllibTransport:
    """Real HTTP. Used only when a run is started with --live."""

    def get(self, url: str):
        req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT, "Accept": "text/html"})
        try:
            with urllib.request.urlopen(req, timeout=30) as resp:  # noqa: S310 host is allow-listed
                raw = resp.read(3_000_000)
                charset = resp.headers.get_content_charset() or "utf-8"
                return resp.status, raw.decode(charset, "replace")
        except urllib.error.HTTPError as e:
            return e.code, ""
        except (urllib.error.URLError, TimeoutError) as e:
            return 0, str(e)


class DictTransport:
    def __init__(self, pages: dict):
        self.pages = pages

    def get(self, url: str):
        return self.pages.get(url, (404, ""))


class FixtureTransport:
    """Serves https://<host>/<path> from fixtures/<week>/<host>/<path>.html."""

    def __init__(self, root: Path, week: str):
        self.base = Path(root) / week

    def get(self, url: str):
        u = urlparse(url)
        path = u.path.strip("/") or "index"
        if path == "robots.txt":
            f = self.base / u.netloc / "robots.txt"
        else:
            f = self.base / u.netloc / (path + ".html")
        if not f.exists():
            return 404, ""
        return 200, f.read_text(encoding="utf-8")


class PoliteFetcher:
    def __init__(self, transport, allowed_hosts, min_delay: float = 10.0, clock=time.monotonic, sleep=time.sleep):
        self.transport = transport
        self.allowed = {h.lower() for h in allowed_hosts}
        self.min_delay = float(min_delay)
        self.clock = clock
        self.sleep = sleep
        self._last: dict[str, float] = {}
        self._robots: dict[str, urllib.robotparser.RobotFileParser | None] = {}

    def _wait(self, host: str, delay: float):
        last = self._last.get(host)
        if last is not None:
            gap = delay - (self.clock() - last)
            if gap > 0:
                self.sleep(gap)
        self._last[host] = self.clock()

    def _robots_for(self, scheme: str, host: str):
        if host not in self._robots:
            self._wait(host, self.min_delay)
            status, body = self.transport.get(f"{scheme}://{host}/robots.txt")
            rp = urllib.robotparser.RobotFileParser()
            if status == 200:
                rp.parse(body.splitlines())
            elif status in (401, 403):
                rp.parse(["User-agent: *", "Disallow: /"])
            else:
                rp.parse([])
            self._robots[host] = rp
        return self._robots[host]

    def get(self, url: str) -> str:
        u = urlparse(url)
        host = u.netloc.lower()
        if host not in self.allowed:
            raise FetchBlocked("not_registered", f"{host} is not a registered competitor site")
        rp = self._robots_for(u.scheme or "https", host)
        if not rp.can_fetch(AGENT_TOKEN, url):
            raise FetchBlocked("robots", f"robots.txt on {host} asks bots not to read {u.path or '/'}")
        delay = max(self.min_delay, float(rp.crawl_delay(AGENT_TOKEN) or 0))
        self._wait(host, delay)
        status, body = self.transport.get(url)
        if status != 200:
            raise FetchBlocked(f"http_{status}", f"{url} answered HTTP {status}")
        if CHALLENGE_RE.search(body[:200_000]):
            raise FetchBlocked("challenge", f"{url} showed a bot check, so it was skipped")
        if SIGN_IN_RE.search(body[:200_000]):
            raise FetchBlocked("sign_in", f"{url} asks for a sign-in, so it was skipped")
        return body

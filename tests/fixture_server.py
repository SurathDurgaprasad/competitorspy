"""Local http.server that serves a made-up fixture site (test/demo utility only).

Each FixtureSite serves one directory: fixtures/sites/<name>/week<N>/.
Switch weeks by setting ``site.week``. Every request is appended to ``site.log``
so tests can prove which paths were (and were never) requested, inspect the
User-Agent and conditional-GET headers, and measure request spacing.
"""
from __future__ import annotations

import hashlib
import threading
import time
from email.utils import formatdate
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

FIXTURES_ROOT = Path(__file__).resolve().parent.parent / "fixtures" / "sites"

# Fixed Last-Modified dates per week (deterministic).
_WEEK_EPOCH = {1: 1765065600, 2: 1765670400}  # 2025-12-07 / 2025-12-14 style fixed instants


class FixtureSite:
    def __init__(self, name: str, *, use_etag: bool = True, use_last_modified: bool = True,
                 host: str = "127.0.0.1", port: int = 0):
        self.name = name
        self.root = FIXTURES_ROOT / name
        if not self.root.is_dir():
            raise FileNotFoundError(self.root)
        self.week = 1
        self.use_etag = use_etag
        self.use_last_modified = use_last_modified
        self.log: list[dict] = []
        # path -> (status, headers, body bytes, delay seconds); for edge-case tests
        self.special: dict[str, tuple[int, dict, bytes, float]] = {}
        self._lock = threading.Lock()
        site = self

        class Handler(BaseHTTPRequestHandler):
            server_version = "FixtureServer/1.0"

            def log_message(self, fmt, *args):  # keep test output quiet
                pass

            def do_GET(self):
                site._handle(self)

            def do_HEAD(self):
                site._handle(self, head=True)

        self.httpd = ThreadingHTTPServer((host, port), Handler)
        self.host = host
        self.port = self.httpd.server_address[1]
        self._thread: threading.Thread | None = None

    # ------------------------------------------------------------------
    @property
    def base_url(self) -> str:
        return f"http://{self.host}:{self.port}"

    def url(self, path: str) -> str:
        return self.base_url + path

    def start(self) -> "FixtureSite":
        self._thread = threading.Thread(target=self.httpd.serve_forever, daemon=True)
        self._thread.start()
        return self

    def stop(self) -> None:
        self.httpd.shutdown()
        self.httpd.server_close()
        if self._thread:
            self._thread.join(timeout=5)

    def __enter__(self):
        return self.start()

    def __exit__(self, *exc):
        self.stop()

    def paths_requested(self) -> list[str]:
        with self._lock:
            return [e["path"] for e in self.log]

    def clear_log(self) -> None:
        with self._lock:
            self.log.clear()

    # ------------------------------------------------------------------
    def _resolve(self, path: str) -> Path | None:
        path = path.split("?", 1)[0]
        if path.endswith("/"):
            path += "index.html"
        rel = path.lstrip("/")
        target = (self.root / f"week{self.week}" / rel).resolve()
        base = (self.root / f"week{self.week}").resolve()
        if base not in target.parents and target != base:
            return None
        return target if target.is_file() else None

    def _handle(self, h: BaseHTTPRequestHandler, head: bool = False) -> None:
        entry = {
            "time": time.monotonic(),
            "method": h.command,
            "path": h.path,
            "user_agent": h.headers.get("User-Agent"),
            "if_none_match": h.headers.get("If-None-Match"),
            "if_modified_since": h.headers.get("If-Modified-Since"),
            "cookie": h.headers.get("Cookie"),
            "authorization": h.headers.get("Authorization"),
            "status": None,
        }
        special = self.special.get(h.path.split("?", 1)[0])
        if special is not None:
            status, headers, body, delay = special
            entry["status"] = status
            self._record(entry)
            if delay:
                time.sleep(delay)
            try:
                h.send_response(status)
                for k, v in headers.items():
                    h.send_header(k, v)
                h.send_header("Content-Length", str(len(body)))
                h.end_headers()
                if not head:
                    h.wfile.write(body)
            except (ConnectionError, OSError):
                pass
            return

        target = self._resolve(h.path)
        if target is None:
            entry["status"] = 404
            self._record(entry)
            body = b"not found"
            h.send_response(404)
            h.send_header("Content-Type", "text/plain")
            h.send_header("Content-Length", str(len(body)))
            h.end_headers()
            if not head:
                h.wfile.write(body)
            return

        data = target.read_bytes()
        etag = '"' + hashlib.sha256(data).hexdigest()[:16] + '"'
        # Same bytes in both weeks -> same Last-Modified (week 1); otherwise week date.
        week1_file = self.root / "week1" / target.relative_to(self.root / f"week{self.week}")
        same_as_w1 = week1_file.is_file() and week1_file.read_bytes() == data
        last_modified = formatdate(_WEEK_EPOCH[1 if same_as_w1 else self.week], usegmt=True)

        not_modified = False
        inm = h.headers.get("If-None-Match")
        ims = h.headers.get("If-Modified-Since")
        if self.use_etag and inm is not None:
            not_modified = inm.strip() == etag
        elif self.use_last_modified and ims is not None:
            not_modified = ims.strip() == last_modified

        ctype = "text/plain; charset=utf-8" if target.suffix == ".txt" else "text/html; charset=utf-8"
        if not_modified:
            entry["status"] = 304
            self._record(entry)
            h.send_response(304)
            if self.use_etag:
                h.send_header("ETag", etag)
            h.end_headers()
            return

        entry["status"] = 200
        self._record(entry)
        h.send_response(200)
        h.send_header("Content-Type", ctype)
        h.send_header("Content-Length", str(len(data)))
        if self.use_etag:
            h.send_header("ETag", etag)
        if self.use_last_modified:
            h.send_header("Last-Modified", last_modified)
        h.end_headers()
        if not head:
            h.wfile.write(data)

    def _record(self, entry: dict) -> None:
        with self._lock:
            self.log.append(entry)

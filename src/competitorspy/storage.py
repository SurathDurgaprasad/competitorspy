"""SQLite snapshot storage. One row per (competitor, url, ISO week)."""
from __future__ import annotations

import json
import sqlite3
import zlib
from dataclasses import dataclass
from pathlib import Path

from .extract import PageContent

_SCHEMA = """
CREATE TABLE IF NOT EXISTS snapshots (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    competitor TEXT NOT NULL,
    url TEXT NOT NULL,
    page_type TEXT NOT NULL,
    week TEXT NOT NULL,
    fetched_at TEXT NOT NULL,
    status TEXT NOT NULL,
    http_status INTEGER,
    etag TEXT,
    last_modified TEXT,
    content_hash TEXT,
    content_json TEXT,
    raw_html BLOB,
    message TEXT NOT NULL DEFAULT '',
    UNIQUE (competitor, url, week)
);
CREATE INDEX IF NOT EXISTS ix_snap_lookup ON snapshots (competitor, url, week);
"""


@dataclass
class Snapshot:
    competitor: str
    url: str
    page_type: str
    week: str
    fetched_at: str
    status: str  # ok | not_modified | skipped | error
    http_status: int | None = None
    etag: str | None = None
    last_modified: str | None = None
    content: PageContent | None = None
    message: str = ""
    raw_html: str | None = None
    content_hash: str | None = None

    def __post_init__(self):
        if self.content is not None and self.content_hash is None:
            self.content_hash = self.content.content_hash()


class Store:
    def __init__(self, path: str | Path):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.conn = sqlite3.connect(self.path)
        self.conn.row_factory = sqlite3.Row
        self.conn.executescript(_SCHEMA)

    def close(self) -> None:
        self.conn.close()

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.close()

    def save(self, s: Snapshot) -> None:
        raw = zlib.compress(s.raw_html.encode("utf-8")) if s.raw_html is not None else None
        content_json = json.dumps(s.content.to_dict(), ensure_ascii=False) if s.content else None
        with self.conn:
            self.conn.execute(
                """INSERT INTO snapshots (competitor, url, page_type, week, fetched_at, status, http_status,
                       etag, last_modified, content_hash, content_json, raw_html, message)
                   VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)
                   ON CONFLICT (competitor, url, week) DO UPDATE SET
                       page_type=excluded.page_type, fetched_at=excluded.fetched_at, status=excluded.status,
                       http_status=excluded.http_status, etag=excluded.etag,
                       last_modified=excluded.last_modified, content_hash=excluded.content_hash,
                       content_json=excluded.content_json, raw_html=excluded.raw_html,
                       message=excluded.message""",
                (s.competitor, s.url, s.page_type, s.week, s.fetched_at, s.status, s.http_status, s.etag,
                 s.last_modified, s.content_hash, content_json, raw, s.message))

    @staticmethod
    def _row(r: sqlite3.Row) -> Snapshot:
        content = PageContent.from_dict(json.loads(r["content_json"])) if r["content_json"] else None
        raw = zlib.decompress(r["raw_html"]).decode("utf-8") if r["raw_html"] is not None else None
        return Snapshot(competitor=r["competitor"], url=r["url"], page_type=r["page_type"], week=r["week"],
                        fetched_at=r["fetched_at"], status=r["status"], http_status=r["http_status"],
                        etag=r["etag"], last_modified=r["last_modified"], content=content,
                        message=r["message"], raw_html=raw, content_hash=r["content_hash"])

    def get(self, competitor: str, url: str, week: str) -> Snapshot | None:
        r = self.conn.execute("SELECT * FROM snapshots WHERE competitor=? AND url=? AND week=?",
                              (competitor, url, week)).fetchone()
        return self._row(r) if r else None

    def previous_snapshot(self, competitor: str, url: str, week: str) -> Snapshot | None:
        """Latest snapshot with content from a week strictly before ``week`` (the diff baseline)."""
        r = self.conn.execute(
            """SELECT * FROM snapshots WHERE competitor=? AND url=? AND week<? AND content_json IS NOT NULL
               ORDER BY week DESC LIMIT 1""", (competitor, url, week)).fetchone()
        return self._row(r) if r else None

    def latest_with_content(self, competitor: str, url: str, week: str) -> Snapshot | None:
        """Latest snapshot with content up to and including ``week`` (source of ETag/Last-Modified)."""
        r = self.conn.execute(
            """SELECT * FROM snapshots WHERE competitor=? AND url=? AND week<=? AND content_json IS NOT NULL
               ORDER BY week DESC LIMIT 1""", (competitor, url, week)).fetchone()
        return self._row(r) if r else None

    def week_snapshots(self, week: str) -> list[Snapshot]:
        rows = self.conn.execute("SELECT * FROM snapshots WHERE week=? ORDER BY id", (week,)).fetchall()
        return [self._row(r) for r in rows]

    def weeks(self) -> list[str]:
        return [r[0] for r in self.conn.execute("SELECT DISTINCT week FROM snapshots ORDER BY week")]

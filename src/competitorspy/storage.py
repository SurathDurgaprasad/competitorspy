"""Snapshot storage. One row per (client, competitor, url, ISO week).

Two backends share every query:

* ``Store``: a SQLite file (the default; the laptop and the Docker/VM setup use it).
* ``PostgresStore``: a hosted Postgres such as Supabase, opened by ``open_store()`` when the
  target is a ``postgres://`` / ``postgresql://`` URL (normally from ``CS_DATABASE_URL``).
  It needs the ``psycopg`` package (``pip install -e ".[hosted]"``), imported only then.

``client`` keeps several clients apart in one database (``run-all`` over a folder of
configs). A single personal config uses the empty client id.
"""
from __future__ import annotations

import json
import sqlite3
import zlib
from dataclasses import dataclass
from pathlib import Path

from .extract import PageContent

_COLUMNS = """
    client TEXT NOT NULL DEFAULT '',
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
    raw_html {blob},
    message TEXT NOT NULL DEFAULT '',
    UNIQUE (client, competitor, url, week)"""

_SQLITE_SCHEMA = [
    "CREATE TABLE IF NOT EXISTS {table} (id INTEGER PRIMARY KEY AUTOINCREMENT,"
    + _COLUMNS.format(blob="BLOB") + ")",
    "CREATE INDEX IF NOT EXISTS ix_{table}_lookup ON {table} (client, competitor, url, week)",
]
_PG_SCHEMA = [
    "CREATE TABLE IF NOT EXISTS {table} (id BIGSERIAL PRIMARY KEY,"
    + _COLUMNS.format(blob="BYTEA") + ")",
    "CREATE INDEX IF NOT EXISTS ix_{table}_lookup ON {table} (client, competitor, url, week)",
]
_FIELDS = ("client, competitor, url, page_type, week, fetched_at, status, http_status, etag, "
           "last_modified, content_hash, content_json, raw_html, message")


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
    """SQLite store. Queries are written with ``?`` placeholders; subclasses translate them."""

    table = "snapshots"
    placeholder = "?"

    def __init__(self, path: str | Path, client: str = ""):
        self.client = client
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.conn = sqlite3.connect(self.path)
        self.conn.row_factory = sqlite3.Row
        self._migrate_sqlite()
        for stmt in _SQLITE_SCHEMA:
            self.conn.execute(stmt.format(table=self.table))
        self.conn.commit()

    def _migrate_sqlite(self) -> None:
        """Files made before the client column existed: rebuild the table with client ''."""
        cols = [r[1] for r in self.conn.execute(f"PRAGMA table_info({self.table})")]
        if not cols or "client" in cols:
            return
        old = [c for c in cols if c != "id"]
        self.conn.execute(f"ALTER TABLE {self.table} RENAME TO {self.table}_v1")
        self.conn.execute("DROP INDEX IF EXISTS ix_snap_lookup")
        self.conn.execute(_SQLITE_SCHEMA[0].format(table=self.table))
        self.conn.execute(f"INSERT INTO {self.table} ({', '.join(old)}) "
                          f"SELECT {', '.join(old)} FROM {self.table}_v1 ORDER BY id")
        self.conn.execute(f"DROP TABLE {self.table}_v1")
        self.conn.commit()

    # ------------------------------------------------------------- plumbing
    def _sql(self, sql: str) -> str:
        sql = sql.replace("{table}", self.table)
        return sql if self.placeholder == "?" else sql.replace("?", self.placeholder)

    def _exec(self, sql: str, params: tuple = ()):
        return self.conn.execute(self._sql(sql), params)

    def close(self) -> None:
        self.conn.close()

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.close()

    # ------------------------------------------------------------- queries
    def save(self, s: Snapshot) -> None:
        raw = zlib.compress(s.raw_html.encode("utf-8")) if s.raw_html is not None else None
        content_json = json.dumps(s.content.to_dict(), ensure_ascii=False) if s.content else None
        self._exec(
            f"""INSERT INTO {{table}} ({_FIELDS}) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)
               ON CONFLICT (client, competitor, url, week) DO UPDATE SET
                   page_type=excluded.page_type, fetched_at=excluded.fetched_at, status=excluded.status,
                   http_status=excluded.http_status, etag=excluded.etag,
                   last_modified=excluded.last_modified, content_hash=excluded.content_hash,
                   content_json=excluded.content_json, raw_html=excluded.raw_html,
                   message=excluded.message""",
            (self.client, s.competitor, s.url, s.page_type, s.week, s.fetched_at, s.status, s.http_status,
             s.etag, s.last_modified, s.content_hash, content_json, raw, s.message))
        self.conn.commit()

    @staticmethod
    def _row(r) -> Snapshot:
        content = PageContent.from_dict(json.loads(r["content_json"])) if r["content_json"] else None
        raw = zlib.decompress(bytes(r["raw_html"])).decode("utf-8") if r["raw_html"] is not None else None
        return Snapshot(competitor=r["competitor"], url=r["url"], page_type=r["page_type"], week=r["week"],
                        fetched_at=r["fetched_at"], status=r["status"], http_status=r["http_status"],
                        etag=r["etag"], last_modified=r["last_modified"], content=content,
                        message=r["message"], raw_html=raw, content_hash=r["content_hash"])

    def get(self, competitor: str, url: str, week: str) -> Snapshot | None:
        r = self._exec("SELECT * FROM {table} WHERE client=? AND competitor=? AND url=? AND week=?",
                       (self.client, competitor, url, week)).fetchone()
        return self._row(r) if r else None

    def previous_snapshot(self, competitor: str, url: str, week: str) -> Snapshot | None:
        """Latest snapshot with content from a week strictly before ``week`` (the diff baseline)."""
        r = self._exec(
            """SELECT * FROM {table} WHERE client=? AND competitor=? AND url=? AND week<?
               AND content_json IS NOT NULL ORDER BY week DESC LIMIT 1""",
            (self.client, competitor, url, week)).fetchone()
        return self._row(r) if r else None

    def latest_with_content(self, competitor: str, url: str, week: str) -> Snapshot | None:
        """Latest snapshot with content up to and including ``week`` (source of ETag/Last-Modified)."""
        r = self._exec(
            """SELECT * FROM {table} WHERE client=? AND competitor=? AND url=? AND week<=?
               AND content_json IS NOT NULL ORDER BY week DESC LIMIT 1""",
            (self.client, competitor, url, week)).fetchone()
        return self._row(r) if r else None

    def week_snapshots(self, week: str) -> list[Snapshot]:
        rows = self._exec("SELECT * FROM {table} WHERE client=? AND week=? ORDER BY id",
                          (self.client, week)).fetchall()
        return [self._row(r) for r in rows]

    def weeks(self) -> list[str]:
        return [r["week"] for r in self._exec(
            "SELECT DISTINCT week FROM {table} WHERE client=? ORDER BY week", (self.client,)).fetchall()]


class PostgresStore(Store):
    """The same queries on Postgres (e.g. Supabase). The URL comes from the environment."""

    table = "competitorspy_snapshots"
    placeholder = "%s"

    def __init__(self, url: str, client: str = "", connect=None):
        self.client = client
        self.path = None
        if connect is None:  # tests pass a fake; real use needs psycopg
            import psycopg
            from psycopg.rows import dict_row

            def connect(u):
                return psycopg.connect(u, autocommit=True, row_factory=dict_row)
        self.conn = connect(url)
        for stmt in _PG_SCHEMA:
            self._exec(stmt.format(table=self.table))
        self.conn.commit()


def is_database_url(target: str | Path) -> bool:
    return str(target).startswith(("postgres://", "postgresql://"))


def open_store(target: str | Path, client: str = "") -> Store:
    """A postgres:// or postgresql:// URL opens Postgres; anything else is a SQLite file path."""
    if is_database_url(target):
        return PostgresStore(str(target), client)
    return Store(target, client)

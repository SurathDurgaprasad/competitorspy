"""SQLite store of page snapshots, one row per client, page and run time."""
from __future__ import annotations

import hashlib
import json
import sqlite3

from .extract import PageData

SCHEMA = """
CREATE TABLE IF NOT EXISTS snapshots (
  client TEXT NOT NULL,
  competitor TEXT NOT NULL,
  url TEXT NOT NULL,
  taken_at TEXT NOT NULL,
  html_sha256 TEXT NOT NULL,
  data_json TEXT NOT NULL,
  PRIMARY KEY (client, url, taken_at)
);
"""


class SnapshotStore:
    def __init__(self, path: str):
        self.db = sqlite3.connect(path)
        self.db.executescript(SCHEMA)

    def save(self, client, competitor, url, taken_at, html, page: PageData):
        self.db.execute(
            "INSERT OR REPLACE INTO snapshots VALUES (?,?,?,?,?,?)",
            (client, competitor, url, taken_at, hashlib.sha256(html.encode()).hexdigest(),
             json.dumps(page.to_dict(), ensure_ascii=False)))
        self.db.commit()

    def latest_before(self, client, url, taken_at):
        row = self.db.execute(
            "SELECT data_json FROM snapshots WHERE client=? AND url=? AND taken_at<? ORDER BY taken_at DESC LIMIT 1",
            (client, url, taken_at)).fetchone()
        return PageData.from_dict(json.loads(row[0])) if row else None

    def count(self, client):
        return self.db.execute("SELECT COUNT(*) FROM snapshots WHERE client=?", (client,)).fetchone()[0]


PG_SCHEMA = """
CREATE TABLE IF NOT EXISTS cs_snapshots (
  client TEXT NOT NULL,
  competitor TEXT NOT NULL,
  url TEXT NOT NULL,
  taken_at TEXT NOT NULL,
  html_sha256 TEXT NOT NULL,
  data_json JSONB NOT NULL,
  created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
  PRIMARY KEY (client, url, taken_at)
);
"""


class PostgresSnapshotStore:
    """Same interface as SnapshotStore, for a hosted Postgres such as Supabase.

    Needs the psycopg package (requirements-hosted.txt). The connection string
    comes from the CS_DATABASE_URL environment variable, never from a file.
    """

    def __init__(self, url: str):
        import psycopg  # imported here so the local demo needs no packages
        self.db = psycopg.connect(url, autocommit=True)
        self.db.execute(PG_SCHEMA)

    def save(self, client, competitor, url, taken_at, html, page: PageData):
        self.db.execute(
            "INSERT INTO cs_snapshots (client, competitor, url, taken_at, html_sha256, data_json) "
            "VALUES (%s,%s,%s,%s,%s,%s::jsonb) ON CONFLICT (client, url, taken_at) DO UPDATE SET "
            "competitor=EXCLUDED.competitor, html_sha256=EXCLUDED.html_sha256, data_json=EXCLUDED.data_json",
            (client, competitor, url, taken_at, hashlib.sha256(html.encode()).hexdigest(),
             json.dumps(page.to_dict(), ensure_ascii=False)))

    def latest_before(self, client, url, taken_at):
        row = self.db.execute(
            "SELECT data_json FROM cs_snapshots WHERE client=%s AND url=%s AND taken_at<%s "
            "ORDER BY taken_at DESC LIMIT 1", (client, url, taken_at)).fetchone()
        if not row:
            return None
        data = row[0] if isinstance(row[0], dict) else json.loads(row[0])
        return PageData.from_dict(data)

    def count(self, client):
        return self.db.execute("SELECT COUNT(*) FROM cs_snapshots WHERE client=%s", (client,)).fetchone()[0]


def open_store(target: str):
    """A postgres:// or postgresql:// URL opens Postgres; anything else is a SQLite file path."""
    if target.startswith(("postgres://", "postgresql://")):
        return PostgresSnapshotStore(target)
    return SnapshotStore(target)

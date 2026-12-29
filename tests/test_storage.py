from competitorspy.extract import extract_page
from competitorspy.storage import Snapshot, Store


def snap(week, status="ok", html="<main><h1>Hi</h1></main>", etag='"e1"', url="http://localhost:1/"):
    content = extract_page(html) if status == "ok" else None
    return Snapshot(competitor="A", url=url, page_type="homepage", week=week,
                    fetched_at="2026-12-27T10:00:00Z", status=status, http_status=200,
                    etag=etag, last_modified=None, content=content, message="", raw_html=html)


def test_save_and_reload(tmp_path):
    store = Store(tmp_path / "db" / "s.db")
    store.save(snap("2026-W51"))
    (row,) = store.week_snapshots("2026-W51")
    assert row.content.headlines == ["Hi"]
    assert row.raw_html == "<main><h1>Hi</h1></main>"
    assert row.content_hash == row.content.content_hash()
    store.close()


def test_rerun_same_week_replaces_row(tmp_path):
    store = Store(tmp_path / "s.db")
    store.save(snap("2026-W51", html="<main><h1>One</h1></main>"))
    store.save(snap("2026-W51", html="<main><h1>Two</h1></main>"))
    rows = store.week_snapshots("2026-W51")
    assert len(rows) == 1 and rows[0].content.headlines == ["Two"]


def test_previous_snapshot_is_latest_earlier_week_with_content(tmp_path):
    store = Store(tmp_path / "s.db")
    store.save(snap("2026-W49", html="<main><h1>Old</h1></main>"))
    store.save(snap("2026-W50", html="<main><h1>Newer</h1></main>"))
    store.save(snap("2026-W51", status="error", etag=None))
    prev = store.previous_snapshot("A", "http://localhost:1/", "2026-W52")
    assert prev.week == "2026-W50"
    assert store.previous_snapshot("A", "http://localhost:1/", "2026-W49") is None


def test_latest_validators_for_conditional_get(tmp_path):
    store = Store(tmp_path / "s.db")
    store.save(snap("2026-W50", etag='"abc"'))
    latest = store.latest_with_content("A", "http://localhost:1/", "2026-W52")
    assert latest.etag == '"abc"'


def test_weeks_listing(tmp_path):
    store = Store(tmp_path / "s.db")
    store.save(snap("2026-W52"))
    store.save(snap("2026-W50"))
    assert store.weeks() == ["2026-W50", "2026-W52"]


def test_clients_are_kept_apart_in_one_database(tmp_path):
    a, b = Store(tmp_path / "s.db", client="a"), Store(tmp_path / "s.db", client="b")
    a.save(snap("2026-W51", html="<main><h1>For A</h1></main>"))
    assert b.week_snapshots("2026-W51") == [] and b.weeks() == []
    b.save(snap("2026-W51", html="<main><h1>For B</h1></main>"))  # same competitor + url + week
    assert a.week_snapshots("2026-W51")[0].content.headlines == ["For A"]
    assert b.week_snapshots("2026-W51")[0].content.headlines == ["For B"]


def test_old_sqlite_file_without_client_column_is_migrated(tmp_path):
    import sqlite3
    path = tmp_path / "old.db"
    con = sqlite3.connect(path)
    con.executescript("""
        CREATE TABLE snapshots (id INTEGER PRIMARY KEY AUTOINCREMENT, competitor TEXT NOT NULL,
          url TEXT NOT NULL, page_type TEXT NOT NULL, week TEXT NOT NULL, fetched_at TEXT NOT NULL,
          status TEXT NOT NULL, http_status INTEGER, etag TEXT, last_modified TEXT, content_hash TEXT,
          content_json TEXT, raw_html BLOB, message TEXT NOT NULL DEFAULT '',
          UNIQUE (competitor, url, week));
        CREATE INDEX ix_snap_lookup ON snapshots (competitor, url, week);
        INSERT INTO snapshots (competitor, url, page_type, week, fetched_at, status, message)
          VALUES ('A', 'http://localhost:1/', 'homepage', '2026-W50', 't', 'error', 'down');
    """)
    con.close()
    store = Store(path)
    (row,) = store.week_snapshots("2026-W50")
    assert row.message == "down"
    store.save(snap("2026-W51"))
    assert store.weeks() == ["2026-W50", "2026-W51"]


class _FakePg:
    """Stands in for a psycopg connection: checks the SQL is in Postgres form, runs it on SQLite.

    This proves the hosted code path (placeholders, schema, row access) without a server. It is
    not a substitute for one run against real Postgres before relying on it (see DEPLOY.md).
    """

    def __init__(self):
        import sqlite3
        self.db = sqlite3.connect(":memory:")
        self.db.row_factory = sqlite3.Row
        self.sql: list[str] = []
        self.commits = 0

    def execute(self, sql, params=()):
        self.sql.append(sql)
        assert "?" not in sql
        return self.db.execute(sql.replace("%s", "?").replace("BIGSERIAL", "INTEGER")
                               .replace("BYTEA", "BLOB"), params)

    def commit(self):
        self.commits += 1

    def close(self):
        self.db.close()


def test_postgres_store_uses_postgres_sql_and_same_behaviour():
    from competitorspy.storage import PostgresStore
    fake = _FakePg()
    urls = []
    store = PostgresStore("postgresql://user@db.example/cs", client="c1",
                          connect=lambda u: urls.append(u) or fake)
    assert urls == ["postgresql://user@db.example/cs"]
    assert "BIGSERIAL" in fake.sql[0] and "BYTEA" in fake.sql[0] and "competitorspy_snapshots" in fake.sql[0]
    store.save(snap("2026-W50", html="<main><h1>Old</h1></main>"))
    store.save(snap("2026-W51", html="<main><h1>New</h1></main>"))
    assert any("%s" in s for s in fake.sql)
    assert store.previous_snapshot("A", "http://localhost:1/", "2026-W51").content.headlines == ["Old"]
    assert store.weeks() == ["2026-W50", "2026-W51"]


def test_open_store_picks_backend(tmp_path, monkeypatch):
    from competitorspy import storage
    assert type(storage.open_store(tmp_path / "x.db", "c")) is Store
    seen = []
    monkeypatch.setattr(storage, "PostgresStore", lambda url, client: seen.append((url, client)) or "pg")
    assert storage.open_store("postgres://h/db", "c") == "pg" and seen == [("postgres://h/db", "c")]

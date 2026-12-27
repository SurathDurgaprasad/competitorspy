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

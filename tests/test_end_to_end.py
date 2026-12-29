"""End-to-end: run week 1 and week 2 against three local fixture sites via the CLI."""
import json

import pytest
import yaml

from competitorspy.cli import main
import competitorspy.runner as runner
from conftest import FakeClock, clocked_fetcher, gaps_per_host, install_network_guard, start_sites

INTERVAL = 0.2


def write_config(tmp_path, sites):
    b, q, f = sites["bramblecloud"], sites["quillstack"], sites["ferntide"]
    cfg = {
        "settings": {
            "rate_limit_seconds": INTERVAL, "timeout_seconds": 5,
            "db_path": str(tmp_path / "data" / "cs.db"), "report_dir": str(tmp_path / "reports"),
        },
        "competitors": [
            {"name": "Bramblecloud", "base_url": b.base_url, "pages": [
                {"path": "/", "type": "homepage"},
                {"path": "/pricing.html", "type": "pricing", "item_selector": ".plan"},
                {"path": "/careers.html", "type": "careers"},
                {"path": "/blog.html", "type": "blog"},
                {"path": "/internal/roadmap.html", "type": "other"},
                {"path": "/gone.html", "type": "other"},
            ]},
            {"name": "Quillstack", "base_url": q.base_url, "pages": [
                {"path": "/", "type": "homepage"},
                {"path": "/products.html", "type": "product"},
                {"path": "/pricing.html", "type": "pricing"},
                {"path": "/pricing-beta.html", "type": "pricing"},
                {"path": "/careers.html", "type": "careers"},
            ]},
            {"name": "Ferntide Labs", "base_url": f.base_url,
             "ignore_patterns": [r"[\d,]+ visitors online now"], "pages": [
                {"path": "/", "type": "homepage"},
                {"path": "/pricing.html", "type": "pricing"},
                {"path": "/careers/", "type": "careers"},
                {"path": "/blog.html", "type": "blog"},
            ]},
        ],
    }
    p = tmp_path / "config.yaml"
    p.write_text(yaml.safe_dump(cfg, allow_unicode=True), encoding="utf-8")
    return p


@pytest.fixture(scope="module")
def two_weeks(tmp_path_factory):
    """Run week 1 then week 2 once for the whole module (each run takes a few seconds)."""
    tmp_path = tmp_path_factory.mktemp("e2e")
    with pytest.MonkeyPatch.context() as mp:
        install_network_guard(mp)
        # Run the rate limiter on a fake clock: deterministic spacing checks, no real sleeping.
        clock, fetchers = FakeClock(), []

        def make_fetcher(config):
            s = config.settings
            f = clocked_fetcher(clock, user_agent=s.user_agent, min_interval=s.rate_limit_seconds,
                                timeout=s.timeout_seconds, max_bytes=s.max_bytes)
            fetchers.append(f)
            return f

        mp.setattr(runner, "make_fetcher", make_fetcher)
        sites = start_sites()
        try:
            cfg = write_config(tmp_path, sites)
            assert main(["run", "--config", str(cfg), "--week", "2026-W51"]) == 0
            for s in sites.values():
                s.week = 2
            assert main(["run", "--config", str(cfg), "--week", "2026-W52"]) == 0
            report = json.loads((tmp_path / "reports" / "2026-W52" / "report.json").read_text(encoding="utf-8"))
            yield {"cfg": cfg, "report": report, "dir": tmp_path / "reports" / "2026-W52", "sites": sites,
                   "fetchers": fetchers}
        finally:
            for s in sites.values():
                s.stop()


def comp(report, name):
    return next(c for c in report["competitors"] if c["name"] == name)


def changes(report, name):
    return [ch for c in [comp(report, name)] for p in c["pages"] for ch in p["changes"]]


def test_price_changes_detected(two_weeks):
    r = two_weeks["report"]
    b = [c for c in changes(r, "Bramblecloud") if c["kind"] == "pricing_change"]
    assert [(c["old"], c["new"]) for c in b] == [("$9", "$12")]
    q = [c for c in changes(r, "Quillstack") if c["kind"] == "pricing_change"]
    assert [(c["old"], c["new"]) for c in q] == [("€40", "€35")]


def test_new_and_removed_products_detected(two_weeks):
    r = two_weeks["report"]
    q = {(c["kind"], c["item"]) for c in changes(r, "Quillstack")}
    assert ("new_product", "Quill AI Assist") in q
    assert ("removed_product", "Quill Archive") in q
    b = {(c["kind"], c["item"]) for c in changes(r, "Bramblecloud")}
    assert ("new_product", "Scale") in b


def test_new_jobs_blog_posts_headlines_detected(two_weeks):
    kinds = {(c["kind"], c["item"]) for c in changes(two_weeks["report"], "Bramblecloud")}
    assert ("new_job", "Senior Site Reliability Engineer") in kinds
    assert ("new_blog_post", "Introducing the Scale plan") in kinds
    assert any(k == "headline_change" for k, _ in kinds)
    assert any(k == "cta_change" for k, _ in kinds)


def test_volatile_noise_is_ignored(two_weeks):
    r = two_weeks["report"]
    f = comp(r, "Ferntide Labs")
    assert changes(r, "Ferntide Labs") == []
    assert f["score"] == 0 and f["level"] == "none"
    # Ferntide's homepage and pricing really were re-downloaded (200), not 304
    assert sum(1 for p in f["pages"] if p["status"] == "ok") == 2
    # Bramblecloud pages had new timestamps/CSRF tokens too, but no text_change for them
    assert not [c for c in changes(r, "Bramblecloud") if c["kind"] == "text_change"]


def test_disallowed_paths_never_fetched(two_weeks):
    s = two_weeks["sites"]
    assert not any(p.startswith("/internal") for p in s["bramblecloud"].paths_requested())
    assert "/pricing-beta.html" not in s["quillstack"].paths_requested()
    assert not any(p.startswith("/careers") for p in s["ferntide"].paths_requested())
    skipped = two_weeks["report"]["skipped"]
    assert len(skipped) == 3
    assert {x["message"] for x in skipped} == {"skipped: disallowed by robots.txt"}


def test_errors_reported(two_weeks):
    errs = two_weeks["report"]["errors"]
    assert [(e["competitor"], e["url"].rsplit("/", 1)[-1]) for e in errs] == [("Bramblecloud", "gone.html")]
    assert "404" in errs[0]["message"]


def test_conditional_get_used_for_unchanged_pages(two_weeks):
    s = two_weeks["sites"]
    q_careers = [e for e in s["quillstack"].log if e["path"] == "/careers.html"]
    assert [e["status"] for e in q_careers] == [200, 304]
    assert q_careers[1]["if_none_match"]
    f_blog = [e for e in s["ferntide"].log if e["path"] == "/blog.html"]
    assert [e["status"] for e in f_blog] == [200, 304]
    assert f_blog[1]["if_modified_since"] and f_blog[1]["if_none_match"] is None
    page = next(p for p in comp(two_weeks["report"], "Quillstack")["pages"] if p["url"].endswith("careers.html"))
    assert page["status"] == "not_modified" and page["changes"] == []


def test_rate_limit_respected_per_host(two_weeks):
    # One fetcher per weekly run. Every request the servers saw went through the limiter,
    # and within a run no two requests to one host started less than INTERVAL apart.
    fetchers = two_weeks["fetchers"]
    assert len(fetchers) == 2
    assert sum(len(f.starts) for f in fetchers) == sum(len(s.log) for s in two_weeks["sites"].values())
    for f in fetchers:
        gaps = gaps_per_host(f.starts)
        assert len(gaps) == 3
        for host, g in gaps.items():
            assert g and min(g) >= INTERVAL - 1e-9, (host, g)


def test_only_identifiable_user_agent(two_weeks):
    for site in two_weeks["sites"].values():
        assert {e["user_agent"] for e in site.log} == {"competitorspy/1.0"}


def test_scores_and_ordering(two_weeks):
    r = two_weeks["report"]
    assert comp(r, "Bramblecloud")["level"] == "high"
    assert [c["name"] for c in r["competitors"]][-1] == "Ferntide Labs"  # sorted by score
    assert r["totals"]["changes"] == sum(len(changes(r, c["name"])) for c in r["competitors"])


def test_all_three_formats_written(two_weeks):
    d = two_weeks["dir"]
    html = (d / "report.html").read_text(encoding="utf-8")
    md = (d / "report.md").read_text(encoding="utf-8")
    for doc in (html, md):
        assert "$9 → $12" in doc
        assert "Quill AI Assist" in doc
        assert "skipped: disallowed by robots.txt" in doc
        assert "Senior Site Reliability Engineer" in doc
    assert "<script" not in html.lower()  # static, self-contained report


def test_skipped_and_error_pages_not_listed_as_unchanged(two_weeks):
    md = (two_weeks["dir"] / "report.md").read_text(encoding="utf-8")
    quiet_lines = [line for line in md.splitlines() if line.startswith("Pages without changes")]
    assert quiet_lines
    assert not any("roadmap" in line or "gone.html" in line or "pricing-beta" in line for line in quiet_lines)
    assert "1 error." in md and "1 errors" not in md


def test_report_html_escapes_page_content(tmp_path):
    from competitorspy.report import render_html
    rep = {"week": "2026-W52", "previous_week": None, "generated_at": "x", "summary_source": "deterministic",
           "totals": {"competitors": 1, "pages": 1, "changes": 1, "skipped": 0, "errors": 0},
           "competitors": [{"name": "<b>Evil</b>", "score": 50, "level": "medium", "summary": "<script>x</script>",
                            "pages": [], "top_changes": []}],
           "skipped": [], "errors": []}
    html = render_html(rep)
    assert "<script>x</script>" not in html and "&lt;script&gt;" in html


def test_report_command_regenerates(two_weeks, capsys):
    (two_weeks["dir"] / "report.md").unlink()
    assert main(["report", "--config", str(two_weeks["cfg"]), "--week", "2026-W52", "--format", "md"]) == 0
    assert (two_weeks["dir"] / "report.md").exists()


def test_report_defaults_to_latest_week(two_weeks, capsys):
    assert main(["report", "--config", str(two_weeks["cfg"])]) == 0
    assert "2026-W52" in capsys.readouterr().out


def test_first_week_is_baseline(two_weeks):
    rep = json.loads((two_weeks["dir"].parent / "2026-W51" / "report.json").read_text(encoding="utf-8"))
    assert rep["previous_week"] is None
    assert rep["totals"]["changes"] == 0
    assert any(p["status"] == "ok" and p["baseline"] for c in rep["competitors"] for p in c["pages"])


def test_invalid_week_exit_code(tmp_path, capsys):
    cfg = tmp_path / "c.yaml"
    cfg.write_text("competitors:\n  - name: A\n    pages:\n      - url: http://localhost:9/\n", encoding="utf-8")
    assert main(["run", "--config", str(cfg), "--week", "2026-52"]) == 2
    assert "Invalid ISO week" in capsys.readouterr().err


def test_report_without_data_fails_cleanly(tmp_path, capsys):
    cfg = tmp_path / "c.yaml"
    cfg.write_text("settings:\n  db_path: x.db\ncompetitors:\n  - name: A\n    pages:\n      - url: http://localhost:9/\n",
                   encoding="utf-8")
    assert main(["report", "--config", str(cfg), "--week", "2026-W52"]) == 1
    assert "No snapshots" in capsys.readouterr().err

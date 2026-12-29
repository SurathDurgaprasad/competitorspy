"""run-all: every client config in a folder, one bad config does not stop the rest."""
import json

import pytest
import yaml

import competitorspy.runner as runner
from competitorspy.cli import main
from competitorspy.mailer import Mailer
from conftest import FakeClock, clocked_fetcher


class FakeHTTP:
    def __init__(self):
        self.calls = []

    def __call__(self, url, headers, body):
        self.calls.append(json.loads(body))
        return 200, '{"id":"m_%d"}' % len(self.calls)


@pytest.fixture
def fast_fetcher(monkeypatch):
    clock = FakeClock()

    def make_fetcher(config):
        s = config.settings
        return clocked_fetcher(clock, user_agent=s.user_agent, min_interval=s.rate_limit_seconds,
                               timeout=s.timeout_seconds, max_bytes=s.max_bytes)

    monkeypatch.setattr(runner, "make_fetcher", make_fetcher)


def write_clients(folder, sites):
    folder.mkdir()
    b, q = sites["bramblecloud"], sites["quillstack"]
    common = {"rate_limit_seconds": 1, "db_path": "data/clients.db", "report_dir": "reports"}
    (folder / "acme.yaml").write_text(yaml.safe_dump({
        "client": {"id": "acme", "name": "Acme", "email": "owner@acme.example", "plan": "starter"},
        "settings": common,
        "competitors": [{"name": "Bramblecloud", "base_url": b.base_url,
                         "pages": [{"path": "/pricing.html", "type": "pricing"}]}]}), encoding="utf-8")
    # same competitor page as acme, in the same database: must not mix with acme's rows
    (folder / "bolt.yml").write_text(yaml.safe_dump({
        "client": {"id": "bolt", "name": "Bolt"},
        "settings": common,
        "competitors": [{"name": "Bramblecloud", "base_url": b.base_url,
                         "pages": [{"path": "/pricing.html", "type": "pricing"}]},
                        {"name": "Quillstack", "base_url": q.base_url,
                         "pages": [{"path": "/pricing.html", "type": "pricing"}]}]}), encoding="utf-8")
    (folder / "broken.yaml").write_text("competitors: []\n", encoding="utf-8")
    (folder / "notes.txt").write_text("not a config", encoding="utf-8")


def test_run_all_two_weeks_with_one_broken_config(tmp_path, sites, fast_fetcher):
    folder, out = tmp_path / "clients", tmp_path / "out"
    write_clients(folder, sites)
    http = FakeHTTP()
    mailer = Mailer({"CS_SEND_ENABLED": "1", "CS_RESEND_API_KEY": "k", "CS_MAIL_FROM": "r@cs.example"}, http=http)
    args = ["run-all", "--configs-dir", str(folder), "--out", str(out), "--send"]

    assert main(args + ["--week", "2026-W51"], mailer=mailer) == 1   # broken.yaml fails
    s1 = json.loads((out / "run-summary-2026-W51.json").read_text(encoding="utf-8"))
    assert [c.get("client", c.get("config")) for c in s1["clients"]] == ["acme", "bolt", "broken.yaml"]
    assert s1["failed"] == 1 and "error" in s1["clients"][2]
    assert all(c["baseline"] and not c["sent"] for c in s1["clients"][:2])
    assert http.calls == []  # nothing is mailed for a baseline week

    for site in sites.values():
        site.week = 2
    assert main(args + ["--week", "2026-W52"], mailer=mailer) == 1
    s2 = {c.get("client"): c for c in json.loads((out / "run-summary-2026-W52.json").read_text())["clients"]}
    assert s2["acme"]["sent"] and s2["acme"]["changes"] >= 2      # Starter price + new Scale plan
    assert not s2["bolt"]["sent"] and "no client.email" in s2["bolt"]["note"]
    assert [c["to"] for c in http.calls] == [["owner@acme.example"]]
    assert http.calls[0]["subject"].startswith("Competitor changes 2026-W52:")
    assert "<html" in http.calls[0]["html"].lower() and "# Competitor changes" in http.calls[0]["text"]

    acme = json.loads((out / "acme" / "2026-W52" / "report.json").read_text(encoding="utf-8"))
    bolt = json.loads((out / "bolt" / "2026-W52" / "report.json").read_text(encoding="utf-8"))
    assert acme["previous_week"] == bolt["previous_week"] == "2026-W51"
    assert [c["name"] for c in acme["competitors"]] == ["Bramblecloud"]
    assert {c["name"] for c in bolt["competitors"]} == {"Bramblecloud", "Quillstack"}
    assert (folder / "data" / "clients.db").exists()  # one shared SQLite file, rows kept apart


def test_run_all_without_send_writes_reports_only(tmp_path, sites, fast_fetcher):
    folder, out = tmp_path / "clients", tmp_path / "out"
    write_clients(folder, sites)
    (folder / "broken.yaml").unlink()
    http = FakeHTTP()
    mailer = Mailer({"CS_SEND_ENABLED": "1", "CS_RESEND_API_KEY": "k", "CS_MAIL_FROM": "r@cs.example"}, http=http)
    assert main(["run-all", "--configs-dir", str(folder), "--out", str(out), "--week", "2026-W51"],
                mailer=mailer) == 0
    assert http.calls == []
    assert (out / "acme" / "2026-W51" / "report.html").exists()


def test_run_all_empty_folder_is_not_an_error(tmp_path):
    (tmp_path / "clients").mkdir()
    assert main(["run-all", "--configs-dir", str(tmp_path / "clients"), "--out", str(tmp_path / "o"),
                 "--week", "2026-W52"]) == 0
    assert json.loads((tmp_path / "o" / "run-summary-2026-W52.json").read_text())["clients"] == []


def test_run_all_needs_a_client_section(tmp_path, sites, fast_fetcher):
    folder = tmp_path / "clients"
    folder.mkdir()
    (folder / "x.yaml").write_text(yaml.safe_dump({"competitors": [
        {"name": "B", "pages": [{"url": sites["bramblecloud"].url("/")}]}]}), encoding="utf-8")
    assert main(["run-all", "--configs-dir", str(folder), "--out", str(tmp_path / "o"), "--week", "2026-W52"]) == 1
    (c,) = json.loads((tmp_path / "o" / "run-summary-2026-W52.json").read_text())["clients"]
    assert "client:" in c["error"]


def test_run_all_bad_week_and_missing_folder(tmp_path):
    assert main(["run-all", "--configs-dir", str(tmp_path), "--week", "2026-W99"]) == 2
    assert main(["run-all", "--configs-dir", str(tmp_path / "nope")]) == 2


def test_send_with_mailer_switched_off_is_reported_not_raised(tmp_path, sites, fast_fetcher, capsys):
    cfg = tmp_path / "c.yaml"
    cfg.write_text(yaml.safe_dump({
        "client": {"id": "c", "email": "o@c.example"},
        "settings": {"db_path": str(tmp_path / "c.db"), "report_dir": str(tmp_path / "r")},
        "competitors": [{"name": "B", "base_url": sites["bramblecloud"].base_url,
                         "pages": [{"path": "/pricing.html", "type": "pricing"}]}]}), encoding="utf-8")
    assert main(["run", "--config", str(cfg), "--week", "2026-W51"]) == 0
    sites["bramblecloud"].week = 2
    assert main(["run", "--config", str(cfg), "--week", "2026-W52", "--send"], mailer=Mailer({})) == 0
    assert "not sent: sending is off" in capsys.readouterr().out

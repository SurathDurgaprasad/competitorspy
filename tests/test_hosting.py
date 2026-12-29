"""Hosting files stay in step with the CLI: the commands they run must parse, examples must load."""
import re
from pathlib import Path

import yaml

from competitorspy.cli import _parser
from competitorspy.config import load_config

ROOT = Path(__file__).resolve().parent.parent


def test_example_configs_load():
    assert load_config(ROOT / "examples" / "config.yaml").client is None
    assert load_config(ROOT / "examples" / "watchlist.yaml").client.id == "sample-shop"


def _workflow(name):
    return yaml.safe_load((ROOT / ".github" / "workflows" / name).read_text(encoding="utf-8"))


def test_weekly_workflow_is_opt_in_and_reads_only_watchlists():
    wf = _workflow("weekly.yml")
    run = wf["jobs"]["run"]
    # never runs in a repository that has not switched it on (the upstream repo reads no real sites)
    assert run["if"] == "${{ vars.CS_WEEKLY_ENABLED == '1' }}"
    script = "\n".join(s.get("run", "") for s in run["steps"])
    assert "python -m pytest" in script
    line = next(l.strip() for l in script.splitlines() if l.strip().startswith("competitorspy "))
    args = _parser().parse_args(line.replace("$SEND", "--send").replace("$LLM", "--llm").split()[1:])
    assert args.command == "run-all" and args.configs_dir == "watchlists" and args.send and args.llm
    shipped = [p.name for p in (ROOT / "watchlists").iterdir() if p.suffix in (".yaml", ".yml")]
    assert shipped == []


def test_ci_workflow_runs_tests_on_push():
    wf = _workflow("tests.yml")
    on = wf.get("on", wf.get(True))
    assert "push" in on and "pull_request" in on
    assert any("pytest" in s.get("run", "") for s in wf["jobs"]["tests"]["steps"])


def test_dockerfile_default_command_parses():
    text = (ROOT / "Dockerfile").read_text(encoding="utf-8")
    assert 'ENTRYPOINT ["competitorspy"]' in text
    cmd = re.search(r"^CMD \[(.*)\]$", text, re.M).group(1)
    args = _parser().parse_args([a.strip().strip('"') for a in cmd.split(",")])
    assert args.command == "run-all" and not args.send


def _build_demo(tmp_path):
    import importlib.util

    spec = importlib.util.spec_from_file_location("build_demo", ROOT / "demo" / "build_demo.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod.build(tmp_path).read_text(encoding="utf-8")


def test_landing_page_builds_from_sample_report(tmp_path):
    import json as _json

    page = _build_demo(tmp_path)
    assert "__KINDS_JSON__" not in page and "__BRIEF_JSON__" not in page and "__SAMPLE_JSON__" not in page
    kinds = _json.loads(re.search(r"const KINDS = (\[.*?\]);", page).group(1))
    assert {"Pricing change", "New product / plan", "New job posting"} <= {k["label"] for k in kinds}
    brief = _json.loads(re.search(r'<script type="application/json" id="briefData">(.*?)</script>', page, re.S).group(1))
    assert [c["name"] for c in brief["competitors"]][:1] == ["Bramblecloud"]
    assert all(set(ch) == {"label", "title", "old", "new", "detail", "score", "page_url"}
               for c in brief["competitors"] for ch in c["changes"])
    assert (tmp_path / "report.html").read_text(encoding="utf-8").count("<script") == 0
    # the committed page is the built one
    assert (ROOT / "demo" / "index.html").read_text(encoding="utf-8") == page


def test_landing_page_is_free_and_references_files_that_exist(tmp_path):
    page = (ROOT / "demo" / "index.html").read_text(encoding="utf-8")
    for local in re.findall(r'(?:src|href)="(?!https?:|#|mailto:)([^"]+)"', page):
        assert (ROOT / "demo" / local).is_file(), local
    low = page.lower()
    for word in ("₹", "razorpay", "subscribe", "per month", "a month", "buy now", "checkout"):
        assert word not in low, word
    assert "https://github.com/SurathDurgaprasad/competitorspy" in page
    assert "https://platform.claude.com/settings/keys" in page


def test_byok_key_handling_in_the_browser_script():
    js = (ROOT / "demo" / "byok.js").read_text(encoding="utf-8")
    # key kept in session storage unless "remember" is ticked, then local storage
    assert 'remember ? area("localStorage") : area("sessionStorage")' in js
    assert "dangerouslyAllowBrowser: true" in js
    assert "console." not in js           # nothing is logged, the key least of all
    assert "innerHTML = \"\"" in js and ".innerHTML =" not in js.replace('innerHTML = ""', "")
    html = (ROOT / "demo" / "template.html").read_text(encoding="utf-8")
    key_input = re.search(r'<input id="apiKey"[^>]*>', html).group(0)
    assert 'type="password"' in key_input and "value=" not in key_input
    assert re.search(r'<input type="checkbox" id="remember">', html)  # unticked by default


def test_pages_workflow_publishes_demo_only_when_public():
    wf = _workflow("pages.yml")
    on = wf.get("on", wf.get(True))
    assert on["push"]["branches"] == ["main"] and "workflow_dispatch" in on
    assert wf["permissions"] == {"pages": "write", "id-token": "write", "contents": "read"}
    job = wf["jobs"]["deploy"]
    assert job["if"] == "${{ !github.event.repository.private }}"
    uses = [s.get("uses", "") for s in job["steps"]]
    for action in ("actions/configure-pages@v5", "actions/upload-pages-artifact@v3", "actions/deploy-pages@v4"):
        assert action in uses
    upload = next(s for s in job["steps"] if s.get("uses", "").startswith("actions/upload-pages-artifact"))
    assert upload["with"]["path"] == "demo"

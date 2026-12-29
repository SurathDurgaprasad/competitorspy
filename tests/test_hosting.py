"""Hosting files stay in step with the CLI: the commands they run must parse, examples must load."""
import re
from pathlib import Path

import yaml

from competitorspy.cli import _parser
from competitorspy.config import load_config

ROOT = Path(__file__).resolve().parent.parent


def test_example_configs_load():
    assert load_config(ROOT / "examples" / "config.yaml").client is None
    assert load_config(ROOT / "examples" / "client.yaml").client.plan == "growth"


def test_workflow_runs_tests_then_run_all():
    wf = yaml.safe_load((ROOT / ".github" / "workflows" / "weekly.yml").read_text(encoding="utf-8"))
    jobs = wf["jobs"]
    assert jobs["run"]["needs"] == "tests"
    script = "\n".join(s.get("run", "") for s in jobs["run"]["steps"])
    line = next(l.strip() for l in script.splitlines() if l.strip().startswith("competitorspy "))
    args = _parser().parse_args(line.replace("$SEND", "--send").split()[1:])
    assert args.command == "run-all" and args.configs_dir == "clients-live" and args.send


def test_dockerfile_default_command_parses():
    text = (ROOT / "Dockerfile").read_text(encoding="utf-8")
    assert 'ENTRYPOINT ["competitorspy"]' in text
    cmd = re.search(r"^CMD \[(.*)\]$", text, re.M).group(1)
    args = _parser().parse_args([a.strip().strip('"') for a in cmd.split(",")])
    assert args.command == "run-all" and not args.send


def test_landing_page_builds_from_sample_report_and_plans(tmp_path):
    import importlib.util
    import json as _json

    from competitorspy.config import PLANS
    spec = importlib.util.spec_from_file_location("build_demo", ROOT / "demo" / "build_demo.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    page = mod.build(tmp_path).read_text(encoding="utf-8")
    assert "__KINDS_JSON__" not in page and "__PLANS_JSON__" not in page
    plans = _json.loads(re.search(r"const PLANS = (\[.*?\]);", page).group(1))
    assert [p["id"] for p in plans] == list(PLANS)
    kinds = _json.loads(re.search(r"const KINDS = (\[.*?\]);", page).group(1))
    assert {"Pricing change", "New product / plan", "New job posting"} <= {k["label"] for k in kinds}
    assert (tmp_path / "report.html").read_text(encoding="utf-8").count("<script") == 0
    # the committed page is the built one
    assert (ROOT / "demo" / "index.html").read_text(encoding="utf-8") == page

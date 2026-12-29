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

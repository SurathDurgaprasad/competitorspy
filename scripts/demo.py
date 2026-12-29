"""Offline demo: serve the made-up fixture sites on 127.0.0.1, run two weeks, write the sample report.

    .venv\\Scripts\\python scripts\\demo.py

Writes examples/sample-report/report.{html,md,json}. Servers are stopped before exit.
"""
from __future__ import annotations

import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tests"))

from fixture_server import FixtureSite  # noqa: E402

from competitorspy.cli import main  # noqa: E402

CONFIG = ROOT / "examples" / "config.yaml"
OUT = ROOT / "examples" / "sample-report"


def run() -> int:
    shutil.rmtree(ROOT / "examples" / ".demo-data", ignore_errors=True)
    sites = [FixtureSite("bramblecloud", port=8101), FixtureSite("quillstack", port=8102),
             FixtureSite("ferntide", port=8103, use_etag=False)]
    for s in sites:
        s.start()
    try:
        rc = main(["run", "--config", str(CONFIG), "--week", "2026-W51", "--no-report"])
        if rc:
            return rc
        for s in sites:
            s.week = 2
        rc = main(["run", "--config", str(CONFIG), "--week", "2026-W52", "--out", str(OUT)])
        print("\nServer logs (paths requested):")
        for s in sites:
            print(f"  {s.name}: {s.paths_requested()}")
        return rc
    finally:
        for s in sites:
            s.stop()


if __name__ == "__main__":
    sys.exit(run())

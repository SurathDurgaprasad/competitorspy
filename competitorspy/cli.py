"""Command line.

  python3 -m competitorspy run     --config clients/x.json ...   one client
  python3 -m competitorspy run-all --clients-dir clients ...     every client (the weekly job)

Storage: --db takes a SQLite path, or reads CS_DATABASE_URL (postgresql://...) when set.
Email: reports are only written to files unless --send is given and the
mailer's environment switches are on (see mailer.py).
"""
from __future__ import annotations

import argparse
import json
import os
import sys
from datetime import datetime
from pathlib import Path

from .config import load_config
from .mailer import Mailer, SendDisabled
from .monitor import run_week
from .report import render_eml, render_html, render_json, render_text, week_label
from .store import open_store

ROOT = Path(__file__).resolve().parents[1]


def _common(p):
    p.add_argument("--db", default=os.environ.get("CS_DATABASE_URL") or str(ROOT / "output" / "snapshots.sqlite"))
    p.add_argument("--out", default=str(ROOT / "output"))
    p.add_argument("--as-of", default=datetime.now().strftime("%Y-%m-%dT%H:%M"))
    src = p.add_mutually_exclusive_group(required=True)
    src.add_argument("--fixtures-week", help="read the made-up sites in fixtures/<week> instead of the web")
    src.add_argument("--live", action="store_true", help="read the real pages (polite fetcher, robots.txt)")
    p.add_argument("--min-delay", type=float, default=10.0, help="seconds between visits to one site")
    p.add_argument("--sender", default=os.environ.get("CS_MAIL_FROM", "reports@competitorspy.example"))
    p.add_argument("--send", action="store_true", help="email each report (needs CS_SEND_ENABLED=1 and a key)")


def _one(config_path, a, store, mailer):
    cfg = load_config(config_path)
    result = run_week(cfg, store, as_of=a.as_of, fixtures=ROOT / "fixtures", week=a.fixtures_week,
                      live=a.live, min_delay=a.min_delay)
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    stem = f"report-{cfg['client']['id']}-{a.as_of[:10]}"
    html, text = render_html(result), render_text(result)
    (out / f"{stem}.html").write_text(html, encoding="utf-8")
    (out / f"{stem}.txt").write_text(text, encoding="utf-8")
    (out / f"{stem}.json").write_text(render_json(result), encoding="utf-8")
    (out / f"{stem}.eml").write_text(render_eml(result, a.sender), encoding="utf-8")
    sent, note = False, "not sent (no --send)"
    if a.send and not result.baseline:
        subject = f"Competitor watch {week_label(result.as_of)}: {len(result.changes)} changes"
        try:
            note = "sent, id " + mailer.send(cfg["client"]["email"], subject, html, text)
            sent = True
        except SendDisabled as e:
            note = f"not sent: {e}"
    elif result.baseline:
        note = "not sent (first run is a baseline)"
    print(f"{cfg['client']['id']}: {len(result.changes)} changes, {len(result.skipped)} skipped, "
          f"{result.pages_read} read; {note}")
    return {"client": cfg["client"]["id"], "changes": len(result.changes), "skipped": len(result.skipped),
            "pages_read": result.pages_read, "baseline": result.baseline, "sent": sent, "note": note}


def main(argv=None):
    ap = argparse.ArgumentParser(prog="competitorspy")
    sub = ap.add_subparsers(dest="cmd", required=True)
    r = sub.add_parser("run", help="one client")
    r.add_argument("--config", required=True)
    _common(r)
    ra = sub.add_parser("run-all", help="every client config in a folder")
    ra.add_argument("--clients-dir", default=str(ROOT / "clients"))
    _common(ra)
    a = ap.parse_args(argv)

    store = open_store(a.db)
    mailer = Mailer(dict(os.environ))
    configs = [Path(a.config)] if a.cmd == "run" else sorted(Path(a.clients_dir).glob("*.json"))
    results, failed = [], 0
    for path in configs:
        try:
            results.append(_one(path, a, store, mailer))
        except Exception as e:  # one bad client must not stop the others
            failed += 1
            print(f"{path.name}: FAILED {type(e).__name__}: {e}", file=sys.stderr)
            results.append({"client": path.stem, "error": f"{type(e).__name__}: {e}"})
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    (out / f"run-summary-{a.as_of[:10]}.json").write_text(json.dumps({"as_of": a.as_of, "clients": results}, indent=2))
    if failed:
        sys.exit(1)


if __name__ == "__main__":
    main()

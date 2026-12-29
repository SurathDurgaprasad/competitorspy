"""Command line.

  competitorspy run     --config my.yaml          one config: fetch, store, report
  competitorspy report  --config my.yaml          rebuild a stored week's report
  competitorspy run-all --configs-dir clients/    every client config in a folder (the weekly job)

Storage: each config's ``db_path`` (SQLite), unless ``CS_DATABASE_URL`` holds a postgres:// URL.
Email: reports are only written to files unless ``--send`` is given and the mailer's
environment switches are on (see mailer.py).
"""
from __future__ import annotations

import argparse
import json
import os
import sys
from datetime import date
from pathlib import Path

from .config import ConfigError, load_config, validate_week
from .mailer import Mailer, SendDisabled
from .report import FORMATS, ReportError, build_report, render_html, render_markdown, write_report
from .runner import run_week
from .storage import open_store
from .summarize import get_summarizer


def current_week() -> str:
    y, w, _ = date.today().isocalendar()
    return f"{y}-W{w:02d}"


def _parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="competitorspy",
                                description="Polite weekly competitor page-change monitor and report.")
    sub = p.add_subparsers(dest="command", required=True)

    def common(sp, config=True):
        if config:
            sp.add_argument("--config", "-c", required=True, help="Path to the YAML config")
        sp.add_argument("--llm", action="store_true",
                        help="Summarise with Claude if ANTHROPIC_API_KEY is set (default: deterministic)")
        sp.add_argument("--format", choices=("all",) + FORMATS, default="all", help="Report format(s)")
        sp.add_argument("--send", action="store_true",
                        help="Email the report to client.email (needs CS_SEND_ENABLED=1, see .env.example)")

    run = sub.add_parser("run", help="Fetch all pages for a week, store snapshots, write the report")
    common(run)
    run.add_argument("--out", help="Report output directory (default: <report_dir>/<week>)")
    run.add_argument("--week", help="ISO week, e.g. 2026-W52 (default: current week)")
    run.add_argument("--no-report", action="store_true", help="Only fetch and store; skip the report")
    rep = sub.add_parser("report", help="(Re)build the report for a stored week")
    common(rep)
    rep.add_argument("--out", help="Report output directory (default: <report_dir>/<week>)")
    rep.add_argument("--week", help="ISO week (default: latest stored week)")
    ra = sub.add_parser("run-all", help="Run every client config (*.yaml, *.yml) in a folder")
    common(ra, config=False)
    ra.add_argument("--configs-dir", required=True, help="Folder of client configs")
    ra.add_argument("--out", default="output",
                    help="Reports go to <out>/<client id>/<week>/, plus <out>/run-summary-<week>.json")
    ra.add_argument("--week", help="ISO week (default: current week)")
    return p


def _open_store(cfg):
    target = os.environ.get("CS_DATABASE_URL") or cfg.settings.db_path
    return open_store(target, cfg.client.id if cfg.client else "")


def _send(cfg, report, mailer: Mailer) -> tuple[bool, str]:
    """Email one report. Returns (sent, note); never raises for a switched-off mailer."""
    if report["previous_week"] is None:
        return False, "not sent (baseline week, nothing to compare yet)"
    if cfg.client is None or not cfg.client.email:
        return False, "not sent: the config has no client.email"
    t = report["totals"]
    subject = f"Competitor changes {report['week']}: {t['changes']} change{'' if t['changes'] == 1 else 's'}"
    try:
        msg_id = mailer.send(cfg.client.email, subject, render_html(report), render_markdown(report))
    except SendDisabled as e:
        return False, f"not sent: {e}"
    return True, f"sent to {cfg.client.email}" + (f", id {msg_id}" if msg_id else "")


def _write(cfg, store, week, args, out=None, mailer: Mailer | None = None) -> dict:
    summarizer = get_summarizer(args.llm)
    if args.llm and summarizer.source == "deterministic":
        print("note: --llm given but ANTHROPIC_API_KEY is not set; using deterministic summaries",
              file=sys.stderr)
    report = build_report(cfg, store, week, summarizer)
    out = Path(out or args.out) if (out or args.out) else cfg.settings.report_dir / week
    formats = FORMATS if args.format == "all" else (args.format,)
    for path in write_report(report, out, formats):
        print(f"wrote {path}")
    t = report["totals"]
    print(f"{week}: {t['changes']} change(s), {t['skipped']} skipped, {t['errors']} error(s)")
    result = {"changes": t["changes"], "skipped": t["skipped"], "errors": t["errors"],
              "baseline": report["previous_week"] is None, "sent": False, "note": "not sent (no --send)"}
    if args.send:
        result["sent"], result["note"] = _send(cfg, report, mailer or Mailer(os.environ))
        print(result["note"])
    return result


def _run_all(args, mailer: Mailer | None) -> int:
    week = args.week or current_week()
    folder = Path(args.configs_dir)
    if not folder.is_dir():
        print(f"error: {folder} is not a folder", file=sys.stderr)
        return 2
    paths = sorted(p for p in folder.iterdir() if p.suffix in (".yaml", ".yml"))
    out = Path(args.out)
    results, failed = [], 0
    if not paths:
        print(f"no client configs (*.yaml) in {folder}; nothing to do")
    for path in paths:
        try:  # one bad client must not stop the others
            cfg = load_config(path)
            if cfg.client is None:
                raise ConfigError("run-all needs a 'client:' section (id, name, email, plan)")
            print(f"== {cfg.client.id}: {sum(len(c.pages) for c in cfg.competitors)} pages")
            store = _open_store(cfg)
            try:
                counts = run_week(cfg, week, store, log=print)
                res = _write(cfg, store, week, args, out=out / cfg.client.id / week, mailer=mailer)
            finally:
                store.close()
            results.append({"client": cfg.client.id, "fetched": dict(counts), **res})
        except Exception as e:  # noqa: BLE001 - reported per client and in the summary
            failed += 1
            print(f"{path.name}: FAILED {type(e).__name__}: {e}", file=sys.stderr)
            results.append({"config": path.name, "error": f"{type(e).__name__}: {e}"})
    out.mkdir(parents=True, exist_ok=True)
    summary = out / f"run-summary-{week}.json"
    summary.write_text(json.dumps({"week": week, "clients": results, "failed": failed}, indent=2),
                       encoding="utf-8")
    print(f"wrote {summary}; {len(paths) - failed} of {len(paths)} client(s) done")
    return 1 if failed else 0


def main(argv: list[str] | None = None, mailer: Mailer | None = None) -> int:
    args = _parser().parse_args(argv)
    if args.command == "run-all":
        try:
            if args.week:
                validate_week(args.week)
        except ConfigError as e:
            print(f"error: {e}", file=sys.stderr)
            return 2
        return _run_all(args, mailer)
    try:
        cfg = load_config(args.config)
        if args.week:
            validate_week(args.week)
    except ConfigError as e:
        print(f"error: {e}", file=sys.stderr)
        return 2
    store = _open_store(cfg)
    try:
        if args.command == "run":
            week = args.week or current_week()
            print(f"competitorspy run {week}: {sum(len(c.pages) for c in cfg.competitors)} pages, "
                  f"{cfg.settings.rate_limit_seconds:g}s per-host rate limit")
            counts = run_week(cfg, week, store, log=print)
            print("fetched: " + ", ".join(f"{k} {v}" for k, v in sorted(counts.items())))
            if not args.no_report:
                _write(cfg, store, week, args, mailer=mailer)
        else:
            week = args.week or (store.weeks()[-1] if store.weeks() else None)
            if week is None:
                raise ReportError("No snapshots stored yet. Run `competitorspy run` first.")
            _write(cfg, store, week, args, mailer=mailer)
    except ReportError as e:
        print(f"error: {e}", file=sys.stderr)
        return 1
    finally:
        store.close()
    return 0


if __name__ == "__main__":  # pragma: no cover
    sys.exit(main())

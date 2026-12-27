"""Command line: ``competitorspy run`` and ``competitorspy report``."""
from __future__ import annotations

import argparse
import sys
from datetime import date
from pathlib import Path

from .config import ConfigError, load_config, validate_week
from .report import FORMATS, ReportError, build_report, write_report
from .runner import run_week
from .storage import Store
from .summarize import get_summarizer


def current_week() -> str:
    y, w, _ = date.today().isocalendar()
    return f"{y}-W{w:02d}"


def _parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="competitorspy",
                                description="Polite weekly competitor page-change monitor and report.")
    sub = p.add_subparsers(dest="command", required=True)

    def common(sp):
        sp.add_argument("--config", "-c", required=True, help="Path to the YAML config")
        sp.add_argument("--llm", action="store_true",
                        help="Summarise with Claude if ANTHROPIC_API_KEY is set (default: deterministic)")
        sp.add_argument("--format", choices=("all",) + FORMATS, default="all", help="Report format(s)")
        sp.add_argument("--out", help="Report output directory (default: <report_dir>/<week>)")

    run = sub.add_parser("run", help="Fetch all pages for a week, store snapshots, write the report")
    common(run)
    run.add_argument("--week", help="ISO week, e.g. 2026-W52 (default: current week)")
    run.add_argument("--no-report", action="store_true", help="Only fetch and store; skip the report")
    rep = sub.add_parser("report", help="(Re)build the report for a stored week")
    common(rep)
    rep.add_argument("--week", help="ISO week (default: latest stored week)")
    return p


def _write(cfg, store, week, args) -> None:
    summarizer = get_summarizer(args.llm)
    if args.llm and summarizer.source == "deterministic":
        print("note: --llm given but ANTHROPIC_API_KEY is not set; using deterministic summaries",
              file=sys.stderr)
    report = build_report(cfg, store, week, summarizer)
    out = Path(args.out) if args.out else cfg.settings.report_dir / week
    formats = FORMATS if args.format == "all" else (args.format,)
    for path in write_report(report, out, formats):
        print(f"wrote {path}")
    t = report["totals"]
    print(f"{week}: {t['changes']} change(s), {t['skipped']} skipped, {t['errors']} error(s)")


def main(argv: list[str] | None = None) -> int:
    args = _parser().parse_args(argv)
    try:
        cfg = load_config(args.config)
        if args.week:
            validate_week(args.week)
    except ConfigError as e:
        print(f"error: {e}", file=sys.stderr)
        return 2
    store = Store(cfg.settings.db_path)
    try:
        if args.command == "run":
            week = args.week or current_week()
            print(f"competitorspy run {week}: {sum(len(c.pages) for c in cfg.competitors)} pages, "
                  f"{cfg.settings.rate_limit_seconds:g}s per-host rate limit")
            counts = run_week(cfg, week, store, log=print)
            print("fetched: " + ", ".join(f"{k} {v}" for k, v in sorted(counts.items())))
            if not args.no_report:
                _write(cfg, store, week, args)
        else:
            week = args.week or (store.weeks()[-1] if store.weeks() else None)
            if week is None:
                raise ReportError("No snapshots stored yet. Run `competitorspy run` first.")
            _write(cfg, store, week, args)
    except ReportError as e:
        print(f"error: {e}", file=sys.stderr)
        return 1
    finally:
        store.close()
    return 0


if __name__ == "__main__":  # pragma: no cover
    sys.exit(main())

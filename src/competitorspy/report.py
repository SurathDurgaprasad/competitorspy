"""Build the weekly report (dict) and render it as JSON, Markdown and HTML."""
from __future__ import annotations

import json
from pathlib import Path

from jinja2 import Environment, PackageLoader, select_autoescape

from . import __version__
from .config import Config
from .diff import diff_pages, overall_score, significance_level
from .runner import utc_now_iso
from .storage import Store
from .summarize import Summarizer

FORMATS = ("json", "md", "html")


class ReportError(RuntimeError):
    pass


def build_report(config: Config, store: Store, week: str, summarizer: Summarizer,
                 generated_at: str | None = None) -> dict:
    snaps = {(s.competitor, s.url): s for s in store.week_snapshots(week)}
    if not snaps:
        raise ReportError(f"No snapshots stored for {week}. Run `competitorspy run --week {week}` first.")
    competitors, skipped, errors, prev_weeks = [], [], [], set()
    sources = set()
    for comp in config.competitors:
        pages, all_changes = [], []
        for page in comp.pages:
            s = snaps.get((comp.name, page.url))
            entry = {"url": page.url, "type": page.type, "label": page.label, "status": "not_run",
                     "http_status": None, "message": "", "fetched_at": None, "baseline": False,
                     "previous_week": None, "changes": []}
            if s is None:
                entry["message"] = "not fetched in this run (page added to config later?)"
                pages.append(entry)
                continue
            entry.update(status=s.status, http_status=s.http_status, message=s.message, fetched_at=s.fetched_at)
            if s.status in ("ok", "not_modified") and s.content is not None:
                prev = store.previous_snapshot(comp.name, page.url, week)
                if prev is None:
                    entry["baseline"] = True
                else:
                    entry["previous_week"] = prev.week
                    prev_weeks.add(prev.week)
                    for ch in diff_pages(prev.content, s.content, page.type):
                        d = ch.to_dict()
                        d.update(page_url=page.url, page_type=page.type)
                        entry["changes"].append(d)
                        all_changes.append(d)
            elif s.status == "skipped":
                skipped.append({"competitor": comp.name, "url": page.url, "message": s.message})
            else:
                errors.append({"competitor": comp.name, "url": page.url, "http_status": s.http_status,
                               "message": s.message})
            pages.append(entry)
        score = overall_score([c["score"] for c in all_changes])
        summary = summarizer.summarize(comp.name, all_changes, week)
        sources.add(summarizer.source)
        competitors.append({
            "name": comp.name, "score": score, "level": significance_level(score), "summary": summary,
            "summary_source": summarizer.source, "change_count": len(all_changes),
            "top_changes": sorted(all_changes, key=lambda c: -c["score"])[:5], "pages": pages,
        })
    competitors.sort(key=lambda c: (-c["score"], c["name"]))
    return {
        "tool": f"competitorspy {__version__}",
        "week": week,
        "previous_week": max(prev_weeks) if prev_weeks else None,
        "generated_at": generated_at or utc_now_iso(),
        "summary_source": ", ".join(sorted(sources)),
        "totals": {
            "competitors": len(competitors),
            "pages": sum(len(c["pages"]) for c in competitors),
            "changes": sum(c["change_count"] for c in competitors),
            "skipped": len(skipped),
            "errors": len(errors),
        },
        "competitors": competitors,
        "skipped": skipped,
        "errors": errors,
    }


# ------------------------------------------------------------------ markdown
def _md_escape(s: str | None) -> str:
    return (s or "").replace("|", "\\|").replace("\n", " ")


def render_markdown(r: dict) -> str:
    t = r["totals"]
    out = [f"# Competitor changes — {r['week']}", ""]
    base = f"compared with {r['previous_week']}" if r["previous_week"] else "baseline week (nothing to compare yet)"
    out += [f"{_n(t['changes'], 'change')} across {t['competitors']} competitors and {t['pages']} pages, "
            f"{base}. {_n(t['skipped'], 'page')} skipped, {_n(t['errors'], 'error')}.", "",
            f"_Generated {r['generated_at']} by {r['tool']}; summaries: {r['summary_source']}._", ""]
    for c in r["competitors"]:
        out += [f"## {c['name']} — significance {c['score']}/100 ({c['level']})", "", c["summary"], ""]
        for p in c["pages"]:
            if not p["changes"]:
                continue
            out += [f"### {p['type'].capitalize()}: {p['url']}", "",
                    "| Change | What | Old | New | Detail | Score |", "|---|---|---|---|---|---|"]
            for ch in p["changes"]:
                out.append(f"| {ch['label']} | {_md_escape(ch['title'])} | {_md_escape(ch['old'])} | "
                           f"{_md_escape(ch['new'])} | {_md_escape(ch['detail'])} | {ch['score']} |")
            out.append("")
        quiet = [p for p in c["pages"] if not p["changes"] and p["status"] in ("ok", "not_modified")]
        if quiet:
            out.append("Pages without changes: " + ", ".join(
                f"{p['url']} ({_page_state(p)})" for p in quiet) + ".")
            out.append("")
    out += ["## Skipped pages", ""]
    out += [f"- {s['competitor']}: {s['url']} — {s['message']}" for s in r["skipped"]] or ["None."]
    out += ["", "## Errors", ""]
    out += [f"- {e['competitor']}: {e['url']} — {e['message']}" for e in r["errors"]] or ["None."]
    out.append("")
    return "\n".join(out)


def _n(count: int, noun: str) -> str:
    return f"{count} {noun}{'' if count == 1 else 's'}"


def _page_state(p: dict) -> str:
    if p["status"] == "not_modified":
        return "unchanged, 304 Not Modified"
    if p["status"] == "ok" and p["baseline"]:
        return "first snapshot"
    if p["status"] == "ok":
        return "unchanged"
    return p["message"] or p["status"]


# ------------------------------------------------------------------ html
_env = Environment(loader=PackageLoader("competitorspy", "templates"),
                   autoescape=select_autoescape(["html"]), trim_blocks=True, lstrip_blocks=True)
_env.filters["page_state"] = _page_state


def render_html(r: dict) -> str:
    return _env.get_template("report.html").render(r=r)


def write_report(r: dict, out_dir: Path, formats: tuple[str, ...] = FORMATS) -> list[Path]:
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    written = []
    for fmt in formats:
        path = out_dir / f"report.{fmt}"
        if fmt == "json":
            text = json.dumps(r, indent=2, ensure_ascii=False)
        elif fmt == "md":
            text = render_markdown(r)
        else:
            text = render_html(r)
        path.write_text(text, encoding="utf-8", newline="\n")
        written.append(path)
    return written

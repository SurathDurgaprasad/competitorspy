"""Build demo/index.html and demo/report.html from the latest sample run.

Run after:  python3 -m competitorspy run ... --fixtures-week week2 --as-of 2026-12-26T07:00
"""
import json
import shutil
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
from competitorspy.config import PLANS  # noqa: E402

REPORT = HERE.parent / "output" / "report-kaveri-home-2026-12-26"

ICONS = {
    "FRYER": '<svg width="40" height="44" viewBox="0 0 40 44" fill="none" stroke="currentColor" stroke-width="2"><rect x="5" y="6" width="30" height="34" rx="9"/><rect x="11" y="22" width="18" height="12" rx="3"/><circle cx="20" cy="14" r="3"/></svg>',
    "HOB": '<svg width="52" height="40" viewBox="0 0 52 40" fill="none" stroke="currentColor" stroke-width="2"><rect x="3" y="8" width="46" height="26" rx="4"/><circle cx="17" cy="21" r="7"/><circle cx="36" cy="21" r="5"/></svg>',
    "KETTLE": '<svg width="40" height="44" viewBox="0 0 40 44" fill="none" stroke="currentColor" stroke-width="2"><path d="M10 12h18l3 26H7z"/><path d="M28 16c6 0 7 10 1 12"/><path d="M14 8h10"/></svg>',
}


def main():
    data = json.loads(REPORT.with_suffix(".json").read_text(encoding="utf-8"))
    seen, kinds = set(), []
    for c in data["changes"]:
        if c["kind"] in seen:
            continue
        seen.add(c["kind"])
        kinds.append({"label": c["label"], "example": f"{c['competitor']}: {c['summary']}"})
    plans = [dict(id=k, **v) for k, v in PLANS.items()]
    page = (HERE / "template.html").read_text(encoding="utf-8")
    page = page.replace("__KINDS_JSON__", json.dumps(kinds, ensure_ascii=False).replace("</", "<\\/"))
    page = page.replace("__PLANS_JSON__", json.dumps(plans, ensure_ascii=False).replace("</", "<\\/"))
    for k, svg in ICONS.items():
        page = page.replace(f"__ICON_{k}__", svg)
    (HERE / "index.html").write_text(page, encoding="utf-8")
    shutil.copyfile(REPORT.with_suffix(".html"), HERE / "report.html")
    print("built", HERE / "index.html", "and report.html")


if __name__ == "__main__":
    main()

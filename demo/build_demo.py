"""Build demo/index.html (the landing page) and demo/report.html from the sample report.

    python3 demo/build_demo.py          (Windows: .venv\\Scripts\\python demo\\build_demo.py)

Reads examples/sample-report/ (rebuild it first with scripts/demo.py if the report changed).
The hero price board is built from the sample report's price and product changes, and the
Monday brief section from its per-competitor summaries and change lists. The demo/ folder is
a static site (index.html, report.html, config.js, byok.js) with relative paths only;
.github/workflows/pages.yml publishes it to GitHub Pages.
"""
from __future__ import annotations

import json
import shutil
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
REPORT = ROOT / "examples" / "sample-report"


def _script_json(value) -> str:
    return json.dumps(value, ensure_ascii=False).replace("</", "<\\/")


def _board(data: dict) -> list[dict]:
    """The price and product moves for the landing page's price board, biggest first."""
    rows = []
    for comp in data["competitors"]:
        for page in comp["pages"]:
            for ch in page["changes"]:
                if ch["kind"] not in ("pricing_change", "new_product", "removed_product"):
                    continue
                price = ch["detail"][len("price: "):] if (ch["detail"] or "").startswith("price: ") else None
                rows.append({"who": comp["name"], "kind": ch["kind"], "item": ch["item"], "score": ch["score"],
                             "old": ch["old"] if ch["kind"] == "pricing_change" else None,
                             "new": ch["new"] if ch["kind"] == "pricing_change" else price,
                             "detail": ch["detail"], "url": ch["page_url"]})
    return sorted(rows, key=lambda r: -r["score"])


# the fields of each change that the browser may send to Claude (same as summarize.py)
BRIEF_FIELDS = ("label", "title", "old", "new", "detail", "score", "page_url")


def _brief(data: dict) -> dict:
    """Per-competitor template summary and change list for the Monday brief section."""
    comps = []
    for comp in data["competitors"]:
        changes = [{k: ch.get(k) for k in BRIEF_FIELDS} for page in comp["pages"] for ch in page["changes"]]
        comps.append({"name": comp["name"], "score": comp["score"], "level": comp["level"],
                      "summary": comp["summary"], "changes": changes})
    return {"week": data["week"], "previous_week": data["previous_week"], "competitors": comps}


def build(out: Path = HERE) -> Path:
    data = json.loads((REPORT / "report.json").read_text(encoding="utf-8"))
    seen, kinds = set(), []
    for comp in data["competitors"]:
        for page in comp["pages"]:
            for ch in sorted(page["changes"], key=lambda c: -c["score"]):
                if ch["kind"] in seen:
                    continue
                seen.add(ch["kind"])
                kinds.append({"kind": ch["kind"], "label": ch["label"],
                              "example": f"{comp['name']}: {ch['title']}"})
    sample = {"week": data["week"], "previous_week": data["previous_week"], "totals": data["totals"],
              "board": _board(data)}
    page = (HERE / "template.html").read_text(encoding="utf-8")
    page = page.replace("__KINDS_JSON__", _script_json(kinds)).replace("__BRIEF_JSON__", _script_json(_brief(data)))
    page = page.replace("__SAMPLE_JSON__", _script_json(sample))
    out.mkdir(parents=True, exist_ok=True)
    (out / "index.html").write_text(page, encoding="utf-8", newline="\n")
    shutil.copyfile(REPORT / "report.html", out / "report.html")
    if out.resolve() != HERE:  # the browser scripts live next to the page
        for name in ("config.js", "byok.js"):
            shutil.copyfile(HERE / name, out / name)
    return out / "index.html"


if __name__ == "__main__":
    print("built", build(), "and report.html")

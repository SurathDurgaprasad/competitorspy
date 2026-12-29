"""Build demo/index.html (the landing page) and demo/report.html from the sample report.

    python3 demo/build_demo.py          (Windows: .venv\\Scripts\\python demo\\build_demo.py)

Reads examples/sample-report/ (rebuild it first with scripts/demo.py if the report changed)
and the plans table in src/competitorspy/config.py. The hero price board is built from the
sample report's price and product changes. The demo/ folder is a static site: upload
it to any static host (DEPLOY.md suggests Cloudflare Pages).
"""
from __future__ import annotations

import json
import shutil
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(ROOT / "src"))
from competitorspy.config import PLANS  # noqa: E402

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
    plans = [dict(id=k, **v) for k, v in PLANS.items()]
    sample = {"week": data["week"], "previous_week": data["previous_week"], "totals": data["totals"],
              "board": _board(data)}
    page = (HERE / "template.html").read_text(encoding="utf-8")
    page = page.replace("__KINDS_JSON__", _script_json(kinds)).replace("__PLANS_JSON__", _script_json(plans))
    page = page.replace("__SAMPLE_JSON__", _script_json(sample))
    out.mkdir(parents=True, exist_ok=True)
    (out / "index.html").write_text(page, encoding="utf-8", newline="\n")
    shutil.copyfile(REPORT / "report.html", out / "report.html")
    return out / "index.html"


if __name__ == "__main__":
    print("built", build(), "and report.html")

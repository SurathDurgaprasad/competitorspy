"""Change detection between two :class:`PageContent` snapshots, with significance scoring."""
from __future__ import annotations

import difflib
from dataclasses import asdict, dataclass

from .extract import Item, PageContent, Price

ADDED_KIND = {"pricing": "new_product", "product": "new_product", "careers": "new_job",
              "blog": "new_blog_post"}
REMOVED_KIND = {"pricing": "removed_product", "product": "removed_product", "careers": "removed_job",
                "blog": "removed_blog_post"}
BASE_SCORE = {
    "new_product": 45, "removed_product": 50, "new_job": 25, "removed_job": 15,
    "new_blog_post": 15, "removed_blog_post": 10, "new_section": 25, "removed_section": 20,
    "headline_change": 35, "cta_change": 30, "item_changed": 15,
}
KIND_LABEL = {
    "pricing_change": "Pricing change", "new_product": "New product / plan",
    "removed_product": "Removed product / plan", "new_job": "New job posting",
    "removed_job": "Job posting removed", "new_blog_post": "New blog post",
    "removed_blog_post": "Blog post removed", "new_section": "New section",
    "removed_section": "Removed section", "headline_change": "Headline change",
    "cta_change": "Call-to-action change", "item_changed": "Content updated",
    "text_change": "Text change",
}


@dataclass
class Change:
    kind: str
    title: str
    item: str | None = None
    old: str | None = None
    new: str | None = None
    detail: str = ""
    score: int = 0

    @property
    def label(self) -> str:
        return KIND_LABEL.get(self.kind, self.kind)

    def to_dict(self) -> dict:
        d = asdict(self)
        d["label"] = self.label
        return d


# ---------------------------------------------------------------- helpers
def _pct(old: Price, new: Price) -> float | None:
    if old.currency != new.currency or old.amount == 0:
        return None
    return (new.amount - old.amount) / old.amount * 100.0


def _price_changes(old: list[Price], new: list[Price], item: str | None) -> list[Change]:
    if [p.display for p in old] == [p.display for p in new]:
        return []
    prefix = f"{item}: " if item else "Price: "
    if len(old) == len(new) and old:
        out = []
        for o, n in zip(old, new):
            if (o.currency, o.amount) == (n.currency, n.amount):
                continue
            pct = _pct(o, n)
            if pct is None:
                detail, score = f"currency/amount changed ({o.currency} → {n.currency})", 60
            else:
                detail = f"{pct:+.1f}% ({n.currency})"
                score = 50 + min(40, round(abs(pct)))
            out.append(Change("pricing_change", f"{prefix}{o.display} → {n.display}", item,
                              o.display, n.display, detail, score))
        return out
    o_disp = ", ".join(p.display for p in old) or "no price shown"
    n_disp = ", ".join(p.display for p in new) or "no price shown"
    return [Change("pricing_change", f"{prefix}{o_disp} → {n_disp}", item, o_disp, n_disp,
                   "price points added or removed", 60)]


def _keyed(items: list[Item]) -> dict[str, Item]:
    out: dict[str, Item] = {}
    for it in items:
        key, n = it.name.casefold(), 2
        while key in out:
            key = f"{it.name.casefold()}#{n}"
            n += 1
        out[key] = it
    return out


def _paired(kind: str, noun: str, old: list[str], new: list[str]) -> list[Change]:
    removed = [h for h in old if h not in new]
    added = [h for h in new if h not in old]
    out = []
    for i in range(max(len(removed), len(added))):
        o = removed[i] if i < len(removed) else None
        n = added[i] if i < len(added) else None
        if o and n:
            title = f"{noun}: “{o}” → “{n}”"
        elif n:
            title = f"New {noun.lower()}: “{n}”"
        else:
            title = f"{noun} removed: “{o}”"
        out.append(Change(kind, title, None, o, n, "", BASE_SCORE[kind]))
    return out


def _sample(lines: list[str], sign: str, limit: int = 3) -> list[str]:
    return [f"{sign} {line}" for line in lines[:limit]]


# ---------------------------------------------------------------- main
def diff_pages(old: PageContent, new: PageContent, page_type: str) -> list[Change]:
    """Classify the differences between last week's and this week's page content."""
    changes: list[Change] = []
    old_items, new_items = _keyed(old.items), _keyed(new.items)

    for key, it in new_items.items():
        if key not in old_items:
            kind = ADDED_KIND.get(page_type, "new_section")
            score = BASE_SCORE[kind] + (10 if page_type == "pricing" else 0)
            prices = ", ".join(p.display for p in it.prices)
            detail = f"price: {prices}" if prices else " / ".join(it.lines[1:3])
            changes.append(Change(kind, f"{KIND_LABEL[kind]}: {it.name}", it.name, None, it.name,
                                  detail, score))
    for key, it in old_items.items():
        if key not in new_items:
            kind = REMOVED_KIND.get(page_type, "removed_section")
            changes.append(Change(kind, f"{KIND_LABEL[kind]}: {it.name}", it.name, it.name, None,
                                  "", BASE_SCORE[kind]))
    for key, o in old_items.items():
        n = new_items.get(key)
        if n is None:
            continue
        pcs = _price_changes(o.prices, n.prices, o.name)
        changes.extend(pcs)
        if not pcs and o.lines != n.lines:
            rem = [x for x in o.lines if x not in n.lines]
            add = [x for x in n.lines if x not in o.lines]
            changes.append(Change("item_changed", f"{KIND_LABEL['item_changed']}: {o.name}", o.name,
                                  None, None, "\n".join(_sample(rem, "-") + _sample(add, "+")),
                                  BASE_SCORE["item_changed"]))

    if not old.items and not new.items:
        changes.extend(_price_changes(old.prices, new.prices, None))

    changes.extend(_paired("headline_change", "Headline", old.headlines, new.headlines))
    changes.extend(_paired("cta_change", "CTA", old.ctas, new.ctas))

    def other(page: PageContent) -> list[str]:
        covered = set(page.headlines) | set(page.ctas)
        for it in page.items:
            covered.update(it.lines)
        return [line for line in page.lines if line not in covered]

    o_lines, n_lines = other(old), other(new)
    if o_lines != n_lines:
        rem, add = [], []
        for op in difflib.SequenceMatcher(a=o_lines, b=n_lines, autojunk=False).get_opcodes():
            tag, i1, i2, j1, j2 = op
            if tag in ("replace", "delete"):
                rem.extend(o_lines[i1:i2])
            if tag in ("replace", "insert"):
                add.extend(n_lines[j1:j2])
        n = len(rem) + len(add)
        if n:
            changes.append(Change("text_change", f"{n} line(s) of other text changed", None,
                                  "\n".join(rem[:3]) or None, "\n".join(add[:3]) or None,
                                  "\n".join(_sample(rem, "-") + _sample(add, "+")),
                                  min(20, 5 + n)))

    changes.sort(key=lambda c: -c.score)
    return changes


def overall_score(scores: list[int]) -> int:
    """Combine per-change scores: the biggest change dominates, others add a little (0-100)."""
    if not scores:
        return 0
    top = max(scores)
    return min(100, round(top + 0.25 * (sum(scores) - top)))


def significance_level(score: int) -> str:
    if score >= 60:
        return "high"
    if score >= 30:
        return "medium"
    if score > 0:
        return "low"
    return "none"

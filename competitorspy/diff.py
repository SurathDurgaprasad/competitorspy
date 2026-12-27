"""Compare two snapshots of one page and classify what changed."""
from __future__ import annotations

import re
from dataclasses import dataclass, field

from .extract import PageData, parse_price

SEVERITY_ORDER = {"high": 0, "medium": 1, "low": 2}

KIND_LABELS = {
    "price_down": "Price cut",
    "price_up": "Price rise",
    "new_product": "New product",
    "product_removed": "Product removed",
    "product_renamed": "Product renamed",
    "promotion_started": "New offer",
    "promotion_ended": "Offer ended",
    "new_service": "New service",
    "service_removed": "Service removed",
    "job_posted": "New job opening",
    "job_closed": "Job closed",
    "announcement": "Announcement",
    "redesign": "Page redesign",
    "copy_change": "Copy change",
}


@dataclass
class Change:
    kind: str
    severity: str
    summary: str
    url: str
    subject: str = ""
    old: object = None
    new: object = None
    pct: float | None = None
    detail: dict = field(default_factory=dict)

    @property
    def label(self) -> str:
        return KIND_LABELS.get(self.kind, self.kind)

    def to_dict(self):
        d = self.__dict__.copy()
        d["label"] = self.label
        return d


def _money(v, cur):
    if v is None:
        return "no price"
    sym = {"INR": "₹", "USD": "$", "EUR": "€", "GBP": "£"}.get(cur or "INR", "")
    if cur in (None, "INR"):
        s = _indian_grouping(v)
    else:
        s = f"{v:,.2f}".rstrip("0").rstrip(".")
    return f"{sym}{s}"


def _indian_grouping(v: float) -> str:
    whole = int(round(v))
    frac = round(v - int(v), 2)
    s = str(whole)
    if len(s) > 3:
        head, tail = s[:-3], s[-3:]
        head = re.sub(r"(\d)(?=(\d\d)+$)", r"\1,", head)
        s = f"{head},{tail}"
    if frac and abs(frac) >= 0.01:
        s += f"{frac:.2f}"[1:]
    return s


def _norm(s: str) -> str:
    return re.sub(r"[^\w%₹$ ]+", "", s.lower()).strip()


def _sentences(text: str):
    parts = re.split(r"(?<=[.!?])\s+|\n", text or "")
    return [p.strip() for p in parts if len(_norm(p)) > 3]


def _set_diff(old, new):
    on = {_norm(x): x for x in old}
    nn = {_norm(x): x for x in new}
    added = [nn[k] for k in nn if k not in on]
    removed = [on[k] for k in on if k not in nn]
    return added, removed


def compare_pages(old: PageData, new: PageData) -> list[Change]:
    url = new.url or old.url
    out: list[Change] = []
    covered: list[str] = []

    # products and prices
    old_p = {p.key: p for p in old.products}
    new_p = {p.key: p for p in new.products}
    for key, np in new_p.items():
        op = old_p.get(key)
        if op is None:
            out.append(Change("new_product", "high", f"Launched {np.name} at {_money(np.price, np.currency)}",
                              url, np.name, None, np.price))
            covered.append(np.name)
            continue
        if _norm(op.name) != _norm(np.name):
            out.append(Change("product_renamed", "low", f"Renamed {op.name} to {np.name}", url, np.name, op.name, np.name))
            covered += [op.name, np.name]
        if op.price is not None and np.price is not None and op.price != np.price:
            pct = (np.price - op.price) / op.price * 100
            kind = "price_down" if pct < 0 else "price_up"
            severity = "high" if abs(pct) >= 10 else "medium" if abs(pct) >= 2 else "low"
            verb = "Cut" if pct < 0 else "Raised"
            out.append(Change(kind, severity,
                              f"{verb} {np.name} from {_money(op.price, op.currency)} to {_money(np.price, np.currency)} "
                              f"({abs(pct):.0f}% {'lower' if pct < 0 else 'higher'})",
                              url, np.name, op.price, np.price, round(pct, 1),
                              {"was_price": np.was_price}))
            covered.append(np.name)
    for key, op in old_p.items():
        if key not in new_p:
            out.append(Change("product_removed", "medium", f"Stopped listing {op.name}", url, op.name, op.price, None))
            covered.append(op.name)

    # promotions
    added, removed = _set_diff(old.promotions, new.promotions)
    for p in added:
        out.append(Change("promotion_started", "high", f"Started an offer: “{p}”", url, p, None, p))
    for p in removed:
        out.append(Change("promotion_ended", "low", f"Ended an offer: “{p}”", url, p, p, None))
    covered += added + removed

    # services
    added, removed = _set_diff(old.services, new.services)
    for s in added:
        out.append(Change("new_service", "high", f"Added a service: {s}", url, s, None, s))
    for s in removed:
        out.append(Change("service_removed", "medium", f"Dropped a service: {s}", url, s, s, None))
    covered += added + removed

    # jobs
    def job_label(j):
        return f"{j.title} ({j.location})" if j.location else j.title
    added, removed = _set_diff([job_label(j) for j in old.jobs], [job_label(j) for j in new.jobs])
    for j in added:
        out.append(Change("job_posted", "medium", f"Hiring: {j}", url, j, None, j))
    for j in removed:
        out.append(Change("job_closed", "low", f"Closed a job listing: {j}", url, j, j, None))
    covered += added + removed

    # announcements
    added, _ = _set_diff(old.announcements, new.announcements)
    for a in added:
        out.append(Change("announcement", "medium", f"Posted: {a}", url, a, None, a))
    covered += added

    # redesign
    if old.layout_signature and new.layout_signature and old.layout_signature != new.layout_signature:
        nav_added, nav_removed = _set_diff(old.nav, new.nav)
        detail = {"nav_added": nav_added, "nav_removed": nav_removed}
        extra = f" Menu now adds {', '.join(nav_added)}." if nav_added else ""
        out.append(Change("redesign", "medium", f"Changed the page layout.{extra}", url, new.title, None, None, detail=detail))
        covered += nav_added + nav_removed

    # leftover copy changes
    cov = [_norm(c) for c in covered if c]

    def is_covered(sentence):
        n = _norm(sentence)
        return parse_price(sentence) is not None or any(c and (c in n or n in c) for c in cov)
    added, removed = _set_diff(_sentences(old.text), _sentences(new.text))
    added = [s for s in added if not is_covered(s)]
    removed = [s for s in removed if not is_covered(s)]
    if added or removed:
        first = added[0] if added else removed[0]
        out.append(Change("copy_change", "low",
                          f"Reworded the page: “{first[:140]}”" + (f" and {len(added) + len(removed) - 1} more lines" if len(added) + len(removed) > 1 else ""),
                          url, new.title, detail={"added": added[:10], "removed": removed[:10]}))

    out.sort(key=lambda c: SEVERITY_ORDER[c.severity])
    return out

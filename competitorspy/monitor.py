"""One weekly run: read every registered page, store it, compare with last week."""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from urllib.parse import urlparse

from .config import check_plan
from .diff import SEVERITY_ORDER, compare_pages

KIND_PRIORITY = {k: i for i, k in enumerate([
    "price_down", "new_product", "promotion_started", "new_service", "price_up", "product_removed",
    "service_removed", "announcement", "redesign", "job_posted", "promotion_ended", "product_renamed",
    "job_closed", "copy_change"])}
from .extract import extract_page
from .fetch import FetchBlocked, FixtureTransport, PoliteFetcher, UrllibTransport


@dataclass
class ReportedChange:
    competitor: str
    kind: str
    label: str
    severity: str
    summary: str
    urls: list
    page_kinds: list
    old: object = None
    new: object = None
    pct: float | None = None
    detail: dict = field(default_factory=dict)

    def to_dict(self):
        return self.__dict__.copy()


@dataclass
class Skipped:
    competitor: str
    url: str
    reason: str
    message: str


@dataclass
class WeekResult:
    client: dict
    plan: dict
    as_of: str
    baseline: bool
    changes: list
    skipped: list
    pages_read: int
    polite_wait_seconds: float
    competitors: list


def _dedupe_key(kind, summary):
    if kind == "redesign":
        return kind
    return kind + "|" + re.sub(r"\W+", " ", summary.lower()).strip()


def run_week(cfg, store, as_of: str, fixtures=None, week=None, live=False, min_delay=10.0) -> WeekResult:
    plan = check_plan(cfg)
    client = cfg["client"]
    waited = [0.0]
    if live:
        transport, sleep = UrllibTransport(), None
    else:
        transport = FixtureTransport(fixtures, week)

        def sleep(s):  # fixture runs record the wait instead of sleeping
            waited[0] += s
    hosts = {urlparse(c["site"]).netloc for c in cfg["competitors"]}
    kwargs = {"allowed_hosts": hosts, "min_delay": min_delay}
    if sleep:
        t = [0.0]
        kwargs.update(clock=lambda: t[0], sleep=lambda s: (sleep(s), t.__setitem__(0, t[0] + s)))
    fetcher = PoliteFetcher(transport, **kwargs)

    changes, skipped, pages_read, any_previous = [], [], 0, False
    for comp in cfg["competitors"]:
        merged: dict[str, ReportedChange] = {}
        for page in comp["pages"]:
            url = page["url"]
            try:
                html = fetcher.get(url)
            except FetchBlocked as e:
                skipped.append(Skipped(comp["name"], url, e.reason, str(e)))
                continue
            pages_read += 1
            data = extract_page(html, url)
            prev = store.latest_before(client["id"], url, as_of)
            store.save(client["id"], comp["id"], url, as_of, html, data)
            if prev is None:
                continue
            any_previous = True
            for ch in compare_pages(prev, data):
                key = _dedupe_key(ch.kind, ch.summary)
                if key in merged:
                    merged[key].urls.append(url)
                    merged[key].page_kinds.append(page["kind"])
                    continue
                merged[key] = ReportedChange(comp["name"], ch.kind, ch.label, ch.severity, ch.summary, [url],
                                             [page["kind"]], ch.old, ch.new, ch.pct, ch.detail)
        changes.extend(merged.values())
    changes.sort(key=lambda c: (SEVERITY_ORDER[c.severity], KIND_PRIORITY.get(c.kind, 99), c.competitor))
    return WeekResult(client, plan, as_of, not any_previous, changes, skipped, pages_read,
                      waited[0], [c["name"] for c in cfg["competitors"]])

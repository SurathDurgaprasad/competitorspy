"""Weekly run: fetch every configured page politely and store a snapshot per page."""
from __future__ import annotations

from collections import Counter
from datetime import datetime, timezone
from typing import Callable

from .config import Config, validate_week
from .extract import extract_page
from .fetcher import PoliteFetcher
from .storage import Snapshot, Store


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def make_fetcher(config: Config) -> PoliteFetcher:
    s = config.settings
    return PoliteFetcher(user_agent=s.user_agent, min_interval=s.rate_limit_seconds,
                         timeout=s.timeout_seconds, max_bytes=s.max_bytes)


def run_week(config: Config, week: str, store: Store, fetcher: PoliteFetcher | None = None,
             now: Callable[[], str] = utc_now_iso, log: Callable[[str], None] = lambda m: None) -> Counter:
    validate_week(week)
    fetcher = fetcher or make_fetcher(config)
    counts: Counter = Counter()
    for comp in config.competitors:
        patterns = comp.ignore_patterns_for(config.settings)
        for page in comp.pages:
            latest = store.latest_with_content(comp.name, page.url, week)
            res = fetcher.fetch(page.url, etag=latest.etag if latest else None,
                                last_modified=latest.last_modified if latest else None)
            status, html, message = res.status, None, res.message
            etag, last_modified = res.etag, res.last_modified
            if res.status == "ok":
                html = res.body
            elif res.status == "not_modified":
                if latest is not None and latest.raw_html is not None:
                    html = latest.raw_html  # re-extract so current ignore patterns/selectors apply
                else:
                    status, message = "error", "304 Not Modified but no stored copy to reuse"
            content = None
            if html is not None:
                content = extract_page(html, page_type=page.type, selectors=page.selectors or None,
                                       item_selector=page.item_selector,
                                       exclude_selectors=page.exclude_selectors, ignore_patterns=patterns)
            store.save(Snapshot(competitor=comp.name, url=page.url, page_type=page.type, week=week,
                                fetched_at=now(), status=status, http_status=res.http_status, etag=etag,
                                last_modified=last_modified, content=content, message=message,
                                raw_html=html))
            counts[status] += 1
            log(f"  [{status}] {comp.name}: {page.url}" + (f" - {message}" if message else ""))
    return counts

"""Client configuration and plan limits."""
from __future__ import annotations

import json
from pathlib import Path
from urllib.parse import urlparse

PLANS = {
    "starter": {"name": "Starter", "price_inr": 999, "competitors": 3, "pages_per_competitor": 5,
                "features": ["Weekly report by email", "Prices, offers, new products", "Links to every change"]},
    "growth": {"name": "Growth", "price_inr": 2499, "competitors": 8, "pages_per_competitor": 10,
               "features": ["Everything in Starter", "Jobs, services and announcements", "Redesign alerts",
                            "Same-day alert on big price cuts"]},
    "agency": {"name": "Agency", "price_inr": 4999, "competitors": 25, "pages_per_competitor": 15,
               "features": ["Everything in Growth", "Up to 5 client workspaces", "Your logo on reports",
                            "CSV and JSON export"]},
}


class PlanLimitError(ValueError):
    pass


def load_config(path) -> dict:
    cfg = json.loads(Path(path).read_text(encoding="utf-8"))
    for comp in cfg["competitors"]:
        site_host = urlparse(comp["site"]).netloc.lower()
        for page in comp["pages"]:
            host = urlparse(page["url"]).netloc.lower()
            if host != site_host:
                raise ValueError(f"{page['url']} is not on {comp['name']}'s own site ({site_host})")
    return cfg


def check_plan(cfg: dict) -> dict:
    plan = PLANS[cfg["client"].get("plan", "starter")]
    if len(cfg["competitors"]) > plan["competitors"]:
        raise PlanLimitError(f"{plan['name']} covers {plan['competitors']} competitors; this client lists {len(cfg['competitors'])}")
    for comp in cfg["competitors"]:
        if len(comp["pages"]) > plan["pages_per_competitor"]:
            raise PlanLimitError(f"{plan['name']} covers {plan['pages_per_competitor']} pages per competitor; "
                                 f"{comp['name']} has {len(comp['pages'])}")
    return plan

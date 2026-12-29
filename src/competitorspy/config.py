"""YAML configuration: competitors, the pages to watch, and crawler settings."""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path
from urllib.parse import urljoin, urlparse

import yaml

from .extract import DEFAULT_IGNORE_PATTERNS

PAGE_TYPES = ("homepage", "pricing", "product", "careers", "blog", "other")

# Plans for the hosted service (prices in INR a month, before GST). A config with a
# ``client.plan`` is checked against these limits when it loads; the landing page in
# demo/ is built from the same table.
PLANS = {
    "starter": {"name": "Starter", "price_inr": 999, "competitors": 3, "pages_per_competitor": 5,
                "features": ["Weekly report by email", "Prices, plans and products", "Links to every change"]},
    "growth": {"name": "Growth", "price_inr": 2499, "competitors": 8, "pages_per_competitor": 10,
               "features": ["Everything in Starter", "Jobs, blog posts, headlines and calls to action",
                            "Significance score per competitor"]},
    "agency": {"name": "Agency", "price_inr": 4999, "competitors": 25, "pages_per_competitor": 15,
               "features": ["Everything in Growth", "One report per client workspace",
                            "JSON export of every report"]},
}
_CLIENT_ID_RE = re.compile(r"^[a-z0-9][a-z0-9-]{0,62}$")
_EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
DEFAULT_USER_AGENT = "competitorspy/1.0"
_WEEK_RE = re.compile(r"^\d{4}-W(0[1-9]|[1-4]\d|5[0-3])$")


class ConfigError(ValueError):
    pass


def validate_week(week: str) -> str:
    if not isinstance(week, str) or not _WEEK_RE.match(week):
        raise ConfigError(f"Invalid ISO week {week!r}; expected e.g. 2026-W52")
    return week


@dataclass
class Settings:
    user_agent: str = DEFAULT_USER_AGENT
    rate_limit_seconds: float = 1.0
    timeout_seconds: float = 10.0
    max_bytes: int = 2_000_000
    db_path: Path = Path("data/competitorspy.db")
    report_dir: Path = Path("reports")
    ignore_patterns: list[str] = field(default_factory=list)
    llm_model: str | None = None


@dataclass
class PageConfig:
    url: str
    type: str = "homepage"
    selectors: list[str] = field(default_factory=list)
    item_selector: str | None = None
    exclude_selectors: list[str] = field(default_factory=list)
    label: str | None = None


@dataclass
class Competitor:
    name: str
    pages: list[PageConfig]
    base_url: str | None = None
    ignore_patterns: list[str] = field(default_factory=list)

    def ignore_patterns_for(self, settings: Settings) -> list[str]:
        return DEFAULT_IGNORE_PATTERNS + list(settings.ignore_patterns) + list(self.ignore_patterns)


@dataclass
class Client:
    """Who the report is for. Optional for a personal run; needed for ``run-all --send``."""
    id: str
    name: str = ""
    email: str | None = None
    plan: str | None = None


@dataclass
class Config:
    settings: Settings
    competitors: list[Competitor]
    path: Path | None = None
    client: Client | None = None


def _check_patterns(patterns, where: str) -> list[str]:
    if patterns is None:
        return []
    if not isinstance(patterns, list):
        raise ConfigError(f"{where}: ignore_patterns must be a list")
    for p in patterns:
        try:
            re.compile(p)
        except re.error as e:
            raise ConfigError(f"{where}: invalid ignore pattern {p!r}: {e}") from e
    return [str(p) for p in patterns]


def _host(url: str) -> str:
    net = urlparse(url).netloc.lower()
    return net[4:] if net.startswith("www.") else net


def _parse_client(raw, default_id: str | None) -> Client | None:
    if raw is None:
        return None
    if not isinstance(raw, dict):
        raise ConfigError("client must be a mapping")
    cid = str(raw.get("id") or default_id or "").strip().lower()
    if not _CLIENT_ID_RE.match(cid):
        raise ConfigError(f"client id {cid!r} must be lowercase letters, digits and dashes")
    email = raw.get("email")
    if email is not None and not _EMAIL_RE.match(str(email)):
        raise ConfigError(f"client {cid}: email {email!r} does not look like an address")
    plan = raw.get("plan")
    if plan is not None and plan not in PLANS:
        raise ConfigError(f"client {cid}: plan {plan!r} not one of {tuple(PLANS)}")
    return Client(id=cid, name=str(raw.get("name") or cid), email=str(email) if email else None, plan=plan)


def check_plan(cfg: "Config") -> None:
    """Raise ConfigError if the config watches more than the client's plan covers."""
    if cfg.client is None or cfg.client.plan is None:
        return
    plan = PLANS[cfg.client.plan]
    if len(cfg.competitors) > plan["competitors"]:
        raise ConfigError(f"{plan['name']} plan covers {plan['competitors']} competitors; "
                          f"{cfg.client.id} lists {len(cfg.competitors)}")
    for comp in cfg.competitors:
        if len(comp.pages) > plan["pages_per_competitor"]:
            raise ConfigError(f"{plan['name']} plan covers {plan['pages_per_competitor']} pages per "
                              f"competitor; {comp.name} has {len(comp.pages)}")


def _as_list(v) -> list[str]:
    if v is None:
        return []
    return [v] if isinstance(v, str) else [str(x) for x in v]


def parse_config(data: dict, base_dir: Path | None = None, default_client_id: str | None = None) -> Config:
    if not isinstance(data, dict):
        raise ConfigError("Config must be a mapping")
    base_dir = Path(base_dir or ".")
    s = data.get("settings") or {}
    ua = str(s.get("user_agent", DEFAULT_USER_AGENT))
    if not ua.startswith("competitorspy/") or "@" in ua:
        raise ConfigError("user_agent must start with 'competitorspy/' and contain no personal "
                          "information such as e-mail addresses")
    try:
        rate = float(s.get("rate_limit_seconds", 1.0))
        timeout = float(s.get("timeout_seconds", 10.0))
        max_bytes = int(s.get("max_bytes", 2_000_000))
    except (TypeError, ValueError) as e:
        raise ConfigError(f"settings: {e}") from e
    if rate < 0 or timeout <= 0 or max_bytes <= 0:
        raise ConfigError("rate_limit_seconds must be >= 0; timeout_seconds and max_bytes > 0")

    def resolve(p, default):
        p = Path(p or default)
        return p if p.is_absolute() else base_dir / p

    settings = Settings(
        user_agent=ua, rate_limit_seconds=rate, timeout_seconds=timeout, max_bytes=max_bytes,
        db_path=resolve(s.get("db_path"), "data/competitorspy.db"),
        report_dir=resolve(s.get("report_dir"), "reports"),
        ignore_patterns=_check_patterns(s.get("ignore_patterns"), "settings"),
        llm_model=s.get("llm_model"),
    )

    comps_raw = data.get("competitors")
    if not comps_raw or not isinstance(comps_raw, list):
        raise ConfigError("At least one competitor is required")
    competitors = []
    for c in comps_raw:
        name = str(c.get("name") or "").strip()
        if not name:
            raise ConfigError("Each competitor needs a name")
        base_url = c.get("base_url")
        pages = []
        for p in c.get("pages") or []:
            if "url" in p:
                url = str(p["url"])
            elif "path" in p:
                if not base_url:
                    raise ConfigError(f"{name}: page path {p['path']!r} needs a competitor base_url")
                url = urljoin(str(base_url).rstrip("/") + "/", str(p["path"]).lstrip("/"))
            else:
                raise ConfigError(f"{name}: each page needs 'url' or 'path'")
            if urlparse(url).scheme not in ("http", "https"):
                raise ConfigError(f"{name}: only http(s) URLs are allowed, got {url!r}")
            if base_url and _host(url) != _host(str(base_url)):
                raise ConfigError(f"{name}: {url} is not on the competitor's own site "
                                  f"({urlparse(str(base_url)).netloc})")
            ptype = str(p.get("type", "homepage"))
            if ptype not in PAGE_TYPES:
                raise ConfigError(f"{name}: page type {ptype!r} not one of {PAGE_TYPES}")
            pages.append(PageConfig(
                url=url, type=ptype,
                selectors=_as_list(p.get("selectors", p.get("selector"))),
                item_selector=p.get("item_selector"),
                exclude_selectors=_as_list(p.get("exclude_selectors")),
                label=p.get("label"),
            ))
        if not pages:
            raise ConfigError(f"{name}: at least one page is required")
        competitors.append(Competitor(name=name, pages=pages, base_url=base_url,
                                      ignore_patterns=_check_patterns(c.get("ignore_patterns"), name)))
    cfg = Config(settings=settings, competitors=competitors,
                 client=_parse_client(data.get("client"), default_client_id))
    check_plan(cfg)
    return cfg


def load_config(path: str | Path) -> Config:
    path = Path(path)
    try:
        data = yaml.safe_load(path.read_text(encoding="utf-8"))
    except (OSError, yaml.YAMLError) as e:
        raise ConfigError(f"Cannot read config {path}: {e}") from e
    cfg = parse_config(data, base_dir=path.resolve().parent, default_client_id=path.stem.lower())
    cfg.path = path
    return cfg

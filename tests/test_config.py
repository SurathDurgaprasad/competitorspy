import pytest

from competitorspy.config import PLANS, ConfigError, load_config, parse_config, validate_week

GOOD = {
    "settings": {"rate_limit_seconds": 2, "timeout_seconds": 5, "db_path": "x.db",
                 "ignore_patterns": [r"\d+ online"]},
    "competitors": [{
        "name": "Bramblecloud",
        "base_url": "http://localhost:8101",
        "ignore_patterns": [r"promo \w+"],
        "pages": [
            {"path": "/pricing.html", "type": "pricing", "selector": "main", "item_selector": ".plan"},
            {"url": "http://localhost:8101/careers.html", "type": "careers"},
        ],
    }],
}


def test_parse_config_resolves_paths_and_defaults(tmp_path):
    cfg = parse_config(GOOD, base_dir=tmp_path)
    assert cfg.settings.user_agent == "competitorspy/1.0"
    assert cfg.settings.rate_limit_seconds == 2
    assert cfg.settings.db_path == tmp_path / "x.db"
    comp = cfg.competitors[0]
    assert comp.pages[0].url == "http://localhost:8101/pricing.html"
    assert comp.pages[0].selectors == ["main"]
    assert comp.pages[1].type == "careers"
    # global + competitor ignore patterns are combined on top of the defaults
    pats = comp.ignore_patterns_for(cfg.settings)
    assert r"\d+ online" in pats and r"promo \w+" in pats
    assert len(pats) > 2


def test_load_yaml_file(tmp_path):
    p = tmp_path / "c.yaml"
    p.write_text("competitors:\n  - name: A\n    pages:\n      - url: http://localhost:1/\n", encoding="utf-8")
    cfg = load_config(p)
    assert cfg.competitors[0].pages[0].type == "homepage"


@pytest.mark.parametrize("bad", [
    {"competitors": []},
    {"competitors": [{"name": "A", "pages": [{"url": "ftp://localhost/x"}]}]},
    {"competitors": [{"name": "A", "pages": [{"url": "http://localhost/x", "type": "weird"}]}]},
    {"competitors": [{"name": "A", "pages": [{"path": "/x"}]}]},  # path without base_url
    {"competitors": [{"name": "A", "pages": [{"url": "http://localhost/x"}]}],
     "settings": {"ignore_patterns": ["(unclosed"]}},
    # a page on another site than the competitor's base_url
    {"competitors": [{"name": "A", "base_url": "https://a.example", "pages": [{"url": "https://b.example/x"}]}]},
    {"client": {"id": "Bad Id"}, "competitors": [{"name": "A", "pages": [{"url": "http://localhost/x"}]}]},
    {"client": {"id": "c1", "email": "not-an-address"},
     "competitors": [{"name": "A", "pages": [{"url": "http://localhost/x"}]}]},
    {"client": {"id": "c1", "plan": "platinum"},
     "competitors": [{"name": "A", "pages": [{"url": "http://localhost/x"}]}]},
])
def test_invalid_configs_raise(bad, tmp_path):
    with pytest.raises(ConfigError):
        parse_config(bad, base_dir=tmp_path)


def test_user_agent_must_identify_competitorspy(tmp_path):
    bad = {"settings": {"user_agent": "Mozilla/5.0 Chrome"},
           "competitors": [{"name": "A", "pages": [{"url": "http://localhost/x"}]}]}
    with pytest.raises(ConfigError):
        parse_config(bad, base_dir=tmp_path)


def test_rate_limit_floor(tmp_path):
    cfg = {"settings": {"rate_limit_seconds": -1},
           "competitors": [{"name": "A", "pages": [{"url": "http://localhost/x"}]}]}
    with pytest.raises(ConfigError):
        parse_config(cfg, base_dir=tmp_path)


def test_validate_week():
    assert validate_week("2026-W52") == "2026-W52"
    assert validate_week("2026-W01") == "2026-W01"
    for bad in ["2026-52", "2026-W54", "2026-W00", "26-W10", "2026-w10"]:
        with pytest.raises(ConfigError):
            validate_week(bad)


def test_www_and_bare_host_count_as_the_same_site(tmp_path):
    cfg = parse_config({"competitors": [{"name": "A", "base_url": "https://a.example",
                                         "pages": [{"url": "https://www.a.example/pricing"}]}]},
                       base_dir=tmp_path)
    assert cfg.competitors[0].pages[0].url == "https://www.a.example/pricing"


def test_client_section_and_default_id_from_file_name(tmp_path):
    p = tmp_path / "kaveri-home.yaml"
    p.write_text("client: {name: Kaveri Home, email: owner@kaveri.example, plan: starter}\n"
                 "competitors:\n  - name: A\n    pages:\n      - url: http://localhost:1/\n",
                 encoding="utf-8")
    c = load_config(p).client
    assert (c.id, c.name, c.email, c.plan) == ("kaveri-home", "Kaveri Home", "owner@kaveri.example", "starter")
    assert parse_config(GOOD, base_dir=tmp_path).client is None


def _with_plan(plan, competitors, pages):
    return {"client": {"id": "c1", "plan": plan},
            "competitors": [{"name": f"C{i}", "pages": [{"url": f"http://c{i}.example/{j}"} for j in range(pages)]}
                            for i in range(competitors)]}


@pytest.mark.parametrize("plan", sorted(PLANS))
def test_plan_limits(plan, tmp_path):
    lim = PLANS[plan]
    parse_config(_with_plan(plan, lim["competitors"], lim["pages_per_competitor"]), base_dir=tmp_path)
    with pytest.raises(ConfigError, match="competitors"):
        parse_config(_with_plan(plan, lim["competitors"] + 1, 1), base_dir=tmp_path)
    with pytest.raises(ConfigError, match="pages per competitor"):
        parse_config(_with_plan(plan, 1, lim["pages_per_competitor"] + 1), base_dir=tmp_path)

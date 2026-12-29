import time

import pytest

from competitorspy.fetcher import USER_AGENT, PoliteFetcher, RateLimiter
from conftest import FakeClock, clocked_fetcher


def make(interval=0.0, **kw):
    return PoliteFetcher(min_interval=interval, timeout=kw.pop("timeout", 5), use_env_proxy=False, **kw)


def test_identifiable_generic_user_agent(bramble):
    f = make()
    r = f.fetch(bramble.url("/pricing.html"))
    assert r.status == "ok"
    assert USER_AGENT == "competitorspy/1.0"
    assert {e["user_agent"] for e in bramble.log} == {"competitorspy/1.0"}
    # no cookies or credentials are ever sent
    assert all(e["cookie"] is None and e["authorization"] is None for e in bramble.log)


def test_robots_txt_fetched_first_and_disallowed_path_never_requested(bramble):
    f = make()
    r = f.fetch(bramble.url("/internal/roadmap.html"))
    assert r.status == "skipped"
    assert r.message == "skipped: disallowed by robots.txt"
    paths = bramble.paths_requested()
    assert paths == ["/robots.txt"]
    assert not any(p.startswith("/internal") for p in paths)


def test_robots_txt_cached_per_host(bramble):
    f = make()
    f.fetch(bramble.url("/pricing.html"))
    f.fetch(bramble.url("/careers.html"))
    assert bramble.paths_requested().count("/robots.txt") == 1


def test_missing_robots_txt_allows_all(bramble):
    bramble.special["/robots.txt"] = (404, {}, b"", 0)
    r = make().fetch(bramble.url("/pricing.html"))
    assert r.status == "ok"


def test_robots_server_error_means_disallow_all(bramble):
    bramble.special["/robots.txt"] = (503, {}, b"down", 0)
    r = make().fetch(bramble.url("/pricing.html"))
    assert r.status == "skipped"
    assert "robots.txt" in r.message
    assert "/pricing.html" not in bramble.paths_requested()


def test_rate_limit_spaces_requests_per_host(bramble):
    clock = FakeClock()
    f = clocked_fetcher(clock, min_interval=0.3, timeout=5, use_env_proxy=False)
    for p in ["/pricing.html", "/careers.html", "/blog.html"]:
        f.fetch(bramble.url(p))
    assert len(bramble.log) == 4  # robots + 3 pages, each one went through the limiter
    assert len(f.starts) == 4
    times = [t for _, t in f.starts]
    assert [round(b - a, 9) for a, b in zip(times, times[1:])] == [0.3, 0.3, 0.3]


def test_rate_limiter_unit_uses_injected_clock():
    now = [100.0]
    slept = []
    rl = RateLimiter(2.0, monotonic=lambda: now[0], sleep=lambda s: (slept.append(s), now.__setitem__(0, now[0] + s)))
    rl.wait("a:1")
    rl.wait("a:1")
    rl.wait("b:1")  # different host: no wait
    assert slept == [2.0]


def test_crawl_delay_from_robots_is_honoured(bramble):
    bramble.special["/robots.txt"] = (200, {"Content-Type": "text/plain"},
                                      b"User-agent: *\nCrawl-delay: 0.4\nDisallow: /internal/\n", 0)
    clock = FakeClock()
    f = clocked_fetcher(clock, min_interval=0.0, timeout=5, use_env_proxy=False)
    f.fetch(bramble.url("/pricing.html"))
    f.fetch(bramble.url("/careers.html"))
    t = [t for _, t in f.starts]  # robots, pricing, careers
    assert len(t) == 3 == len(bramble.log)
    # robots.txt itself goes out before Crawl-delay is known; every page after it waits 0.4 s
    assert round(t[2] - t[1], 9) == 0.4


def test_conditional_get_with_etag(bramble):
    f = make()
    first = f.fetch(bramble.url("/pricing.html"))
    assert first.etag
    second = f.fetch(bramble.url("/pricing.html"), etag=first.etag, last_modified=first.last_modified)
    assert second.status == "not_modified"
    assert second.http_status == 304
    last = bramble.log[-1]
    assert last["if_none_match"] == first.etag and last["status"] == 304


def test_conditional_get_with_last_modified_only():
    from fixture_server import FixtureSite
    with FixtureSite("ferntide", use_etag=False) as site:
        f = make()
        first = f.fetch(site.url("/blog.html"))
        assert first.etag is None and first.last_modified
        site.week = 2  # blog.html is byte-identical in week 2
        second = f.fetch(site.url("/blog.html"), last_modified=first.last_modified)
        assert second.status == "not_modified"
        assert site.log[-1]["if_modified_since"] == first.last_modified


def test_changed_page_returns_200_despite_conditional_headers(bramble):
    f = make()
    first = f.fetch(bramble.url("/pricing.html"))
    bramble.week = 2
    second = f.fetch(bramble.url("/pricing.html"), etag=first.etag, last_modified=first.last_modified)
    assert second.status == "ok"
    assert "$12" in second.body


def test_timeout_is_reported_as_error(bramble):
    bramble.special["/slow.html"] = (200, {"Content-Type": "text/html"}, b"<p>late</p>", 1.5)
    r = make(timeout=0.3).fetch(bramble.url("/slow.html"))
    assert r.status == "error"
    assert "timed out" in r.message.lower()


@pytest.mark.parametrize("code", [401, 402, 403])
def test_access_restricted_pages_are_not_bypassed(bramble, code):
    bramble.special["/members.html"] = (code, {"WWW-Authenticate": "Basic"}, b"login required", 0)
    r = make().fetch(bramble.url("/members.html"))
    assert r.status == "error"
    assert "not bypass" in r.message
    assert bramble.paths_requested().count("/members.html") == 1  # no retry with credentials


def test_http_404_is_error(bramble):
    r = make().fetch(bramble.url("/nope.html"))
    assert r.status == "error" and r.http_status == 404


def test_redirect_into_disallowed_path_is_not_followed(bramble):
    bramble.special["/old-pricing.html"] = (301, {"Location": "/internal/roadmap.html"}, b"", 0)
    r = make().fetch(bramble.url("/old-pricing.html"))
    assert r.status == "skipped"
    assert "/internal/roadmap.html" not in bramble.paths_requested()


def test_allowed_redirect_is_followed(bramble):
    bramble.special["/old-pricing.html"] = (302, {"Location": "/pricing.html"}, b"", 0)
    r = make().fetch(bramble.url("/old-pricing.html"))
    assert r.status == "ok"
    assert r.final_url.endswith("/pricing.html")


def test_non_http_scheme_rejected():
    r = make().fetch("file:///etc/passwd")
    assert r.status == "error"


def test_oversized_body_is_truncated_error(bramble):
    bramble.special["/huge.html"] = (200, {"Content-Type": "text/html"}, b"a" * 5000, 0)
    r = PoliteFetcher(min_interval=0, timeout=5, max_bytes=1000, use_env_proxy=False).fetch(bramble.url("/huge.html"))
    assert r.status == "error" and "too large" in r.message


@pytest.mark.parametrize("body, message", [
    (b'<html><body><div class="g-recaptcha" data-sitekey="x"></div></body></html>', "bot check"),
    (b"<html><body><h1>Verify you are human</h1></body></html>", "bot check"),
    (b'<html><body><form><input type="password" name="pw"></form></body></html>', "sign-in"),
    (b"<html><body><p>Please sign in to see prices.</p></body></html>", "sign-in"),
])
def test_bot_checks_and_sign_in_walls_are_skipped(bramble, body, message):
    bramble.special["/pricing.html"] = (200, {"Content-Type": "text/html"}, body, 0)
    r = make().fetch(bramble.url("/pricing.html"))
    assert r.status == "skipped" and message in r.message
    assert r.body == ""
    # requested once, never retried
    assert bramble.paths_requested().count("/pricing.html") == 1


def test_prose_about_captcha_or_log_in_links_still_read(bramble):
    body = (b"<html><body><nav><a href='/login'>Log in</a></nav><main><h1>We added CAPTCHA "
            b"support to Forms</h1></main></body></html>")
    bramble.special["/blog.html"] = (200, {"Content-Type": "text/html"}, body, 0)
    assert make().fetch(bramble.url("/blog.html")).status == "ok"

import unittest
from competitorspy.fetch import PoliteFetcher, DictTransport, FetchBlocked, USER_AGENT


class FakeClock:
    def __init__(self):
        self.t = 1000.0
        self.slept = []

    def now(self):
        return self.t

    def sleep(self, s):
        self.slept.append(s)
        self.t += s


def make(pages, delay=5.0, allowed=("rival.example",)):
    clock = FakeClock()
    f = PoliteFetcher(DictTransport(pages), allowed_hosts=allowed, min_delay=delay,
                      clock=clock.now, sleep=clock.sleep)
    return f, clock


ROBOTS = "User-agent: *\nDisallow: /private/\n"


class FetchTest(unittest.TestCase):
    def test_fetches_allowed_page(self):
        f, _ = make({"https://rival.example/robots.txt": (200, ROBOTS),
                     "https://rival.example/pricing": (200, "<html>ok</html>")})
        self.assertEqual(f.get("https://rival.example/pricing"), "<html>ok</html>")

    def test_refuses_unregistered_host(self):
        f, _ = make({})
        with self.assertRaises(FetchBlocked) as e:
            f.get("https://someone-else.example/")
        self.assertEqual(e.exception.reason, "not_registered")

    def test_respects_robots_disallow(self):
        f, _ = make({"https://rival.example/robots.txt": (200, ROBOTS),
                     "https://rival.example/private/prices": (200, "secret")})
        with self.assertRaises(FetchBlocked) as e:
            f.get("https://rival.example/private/prices")
        self.assertEqual(e.exception.reason, "robots")

    def test_robots_rules_for_our_agent(self):
        robots = "User-agent: CompetitorSpyBot\nDisallow: /\n\nUser-agent: *\nAllow: /\n"
        f, _ = make({"https://rival.example/robots.txt": (200, robots),
                     "https://rival.example/": (200, "x")})
        with self.assertRaises(FetchBlocked):
            f.get("https://rival.example/")
        self.assertTrue(USER_AGENT.startswith("CompetitorSpyBot"))

    def test_robots_missing_means_allowed(self):
        f, _ = make({"https://rival.example/": (200, "home")})
        self.assertEqual(f.get("https://rival.example/"), "home")

    def test_stops_on_captcha(self):
        f, _ = make({"https://rival.example/p": (200, '<div class="g-recaptcha"></div>')})
        with self.assertRaises(FetchBlocked) as e:
            f.get("https://rival.example/p")
        self.assertEqual(e.exception.reason, "challenge")

    def test_stops_on_sign_in_wall(self):
        f, _ = make({"https://rival.example/p": (200, '<form><input type="password" name="pw"></form>')})
        with self.assertRaises(FetchBlocked) as e:
            f.get("https://rival.example/p")
        self.assertEqual(e.exception.reason, "sign_in")

    def test_http_errors_are_reported(self):
        f, _ = make({"https://rival.example/p": (429, "slow down")})
        with self.assertRaises(FetchBlocked) as e:
            f.get("https://rival.example/p")
        self.assertEqual(e.exception.reason, "http_429")

    def test_waits_between_requests_to_same_host(self):
        f, clock = make({"https://rival.example/a": (200, "a"), "https://rival.example/b": (200, "b")}, delay=5)
        f.get("https://rival.example/a")
        f.get("https://rival.example/b")
        # robots.txt counts as a request too: robots -> a -> b
        self.assertEqual(clock.slept, [5.0, 5.0])

    def test_robots_crawl_delay_raises_wait(self):
        robots = "User-agent: *\nCrawl-delay: 12\n"
        f, clock = make({"https://rival.example/robots.txt": (200, robots),
                         "https://rival.example/a": (200, "a"), "https://rival.example/b": (200, "b")}, delay=5)
        f.get("https://rival.example/a")
        f.get("https://rival.example/b")
        self.assertEqual(clock.slept, [12.0, 12.0])


if __name__ == "__main__":
    unittest.main()

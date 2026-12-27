import unittest
from competitorspy.extract import PageData, Product, Job
from competitorspy.diff import compare_pages


def page(**kw):
    base = dict(url="https://rival.example/p", title="t", text="same words here", layout_signature="aaa")
    base.update(kw)
    return PageData(**base)


def kinds(changes):
    return sorted(c.kind for c in changes)


class CompareTest(unittest.TestCase):
    def test_no_change(self):
        a = page(products=[Product("Kettle", "k", 1199, "INR")])
        self.assertEqual(compare_pages(a, page(products=[Product("Kettle", "k", 1199, "INR")])), [])

    def test_price_cut_reports_percent(self):
        a = page(products=[Product("Kettle", "k", 1500, "INR")])
        b = page(products=[Product("Kettle", "k", 1200, "INR")])
        [c] = compare_pages(a, b)
        self.assertEqual(c.kind, "price_down")
        self.assertEqual((c.old, c.new), (1500, 1200))
        self.assertAlmostEqual(c.pct, -20.0)
        self.assertIn("20%", c.summary)

    def test_big_price_cut_is_high_severity(self):
        a = page(products=[Product("Kettle", "k", 1500, "INR")])
        b = page(products=[Product("Kettle", "k", 1200, "INR")])
        self.assertEqual(compare_pages(a, b)[0].severity, "high")

    def test_small_price_rise_is_medium(self):
        a = page(products=[Product("Kettle", "k", 1000, "INR")])
        b = page(products=[Product("Kettle", "k", 1030, "INR")])
        c = compare_pages(a, b)[0]
        self.assertEqual((c.kind, c.severity), ("price_up", "medium"))

    def test_new_and_removed_products(self):
        a = page(products=[Product("Kettle", "k", 1)])
        b = page(products=[Product("Toaster", "t", 2)])
        self.assertEqual(kinds(compare_pages(a, b)), ["new_product", "product_removed"])

    def test_product_matched_by_key_even_if_renamed(self):
        a = page(products=[Product("Kettle", "k", 10)])
        b = page(products=[Product("Kettle Pro", "k", 10)])
        self.assertEqual(kinds(compare_pages(a, b)), ["product_renamed"])

    def test_promotions_start_and_end(self):
        a = page(promotions=["Diwali Sale 20% off"])
        b = page(promotions=["New Year sale: flat 30% off"])
        self.assertEqual(kinds(compare_pages(a, b)), ["promotion_ended", "promotion_started"])

    def test_jobs(self):
        a = page(jobs=[Job("Designer", "Bengaluru")])
        b = page(jobs=[Job("Designer", "Bengaluru"), Job("Head of Growth", "Mumbai")])
        [c] = compare_pages(a, b)
        self.assertEqual(c.kind, "job_posted")
        self.assertIn("Head of Growth", c.summary)

    def test_services_and_announcements(self):
        a = page(services=["Installation"])
        b = page(services=["Installation", "Annual maintenance plan"], announcements=["We are now in Pune"])
        self.assertEqual(kinds(compare_pages(a, b)), ["announcement", "new_service"])

    def test_redesign(self):
        self.assertEqual(kinds(compare_pages(page(), page(layout_signature="bbb"))), ["redesign"])

    def test_copy_change_only_when_meaningful(self):
        a = page(text="We make the best kettles in India. Free delivery in 2 days.")
        tiny = page(text="We make the best kettles in India. Free delivery in 2 days!")
        self.assertEqual(compare_pages(a, tiny), [])
        big = page(text="Now with 5 year warranty on every kettle and same-day delivery in 10 cities.")
        c = compare_pages(a, big)
        self.assertEqual(kinds(c), ["copy_change"])
        self.assertTrue(c[0].detail["added"])

    def test_changes_carry_url_for_evidence(self):
        a = page(products=[Product("Kettle", "k", 1500)])
        b = page(products=[Product("Kettle", "k", 1200)])
        self.assertEqual(compare_pages(a, b)[0].url, "https://rival.example/p")


if __name__ == "__main__":
    unittest.main()

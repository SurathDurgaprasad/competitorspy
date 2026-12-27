import os, tempfile, unittest
from pathlib import Path
from competitorspy.config import load_config, PlanLimitError, PLANS
from competitorspy.monitor import run_week
from competitorspy.store import SnapshotStore

ROOT = Path(__file__).resolve().parents[1]
CONFIG = ROOT / "clients" / "kaveri-home.json"
FIX = ROOT / "fixtures"


class MonitorTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.store = SnapshotStore(os.path.join(tempfile.mkdtemp(), "s.sqlite"))
        cls.cfg = load_config(CONFIG)
        cls.week1 = run_week(cls.cfg, cls.store, fixtures=FIX, week="week1", as_of="2026-12-19T07:00")
        cls.week2 = run_week(cls.cfg, cls.store, fixtures=FIX, week="week2", as_of="2026-12-26T07:00")

    def test_first_week_is_a_baseline(self):
        self.assertTrue(self.week1.baseline)
        self.assertEqual(self.week1.changes, [])

    def test_second_week_finds_changes_for_both_competitors(self):
        by = {}
        for c in self.week2.changes:
            by.setdefault(c.competitor, set()).add(c.kind)
        self.assertTrue({"price_down", "new_product", "promotion_started", "job_posted", "new_service",
                         "announcement"} <= by["NovaKitchen"])
        self.assertTrue({"price_up", "product_removed", "redesign", "new_service", "job_closed"} <= by["UrbanBrew"])

    def test_same_change_on_several_pages_is_reported_once_with_all_links(self):
        promos = [c for c in self.week2.changes if c.competitor == "NovaKitchen" and c.kind == "promotion_started"]
        self.assertEqual(len(promos), 1)
        self.assertEqual(len(promos[0].urls), 2)
        redesigns = [c for c in self.week2.changes if c.kind == "redesign"]
        self.assertEqual(len(redesigns), 1)
        self.assertEqual(len(redesigns[0].urls), 4)

    def test_robots_and_bot_checks_are_skipped_and_listed(self):
        reasons = {s.url.rsplit("/", 1)[-1]: s.reason for s in self.week2.skipped}
        self.assertEqual(reasons, {"wholesale-prices": "robots", "offers": "challenge"})

    def test_waits_are_recorded(self):
        self.assertGreaterEqual(self.week2.polite_wait_seconds, 5 * 5)


class PlanTest(unittest.TestCase):
    def test_plan_limits(self):
        cfg = load_config(CONFIG)
        cfg["client"]["plan"] = "starter"
        cfg["competitors"] = cfg["competitors"] * 2
        with self.assertRaises(PlanLimitError):
            from competitorspy.config import check_plan
            check_plan(cfg)

    def test_prices(self):
        self.assertEqual(PLANS["starter"]["price_inr"], 999)
        self.assertEqual(PLANS["agency"]["price_inr"], 4999)


if __name__ == "__main__":
    unittest.main()

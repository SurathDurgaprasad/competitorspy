import os, tempfile, unittest, email
from pathlib import Path
from competitorspy.config import load_config
from competitorspy.monitor import run_week
from competitorspy.store import SnapshotStore
from competitorspy.report import render_html, render_text, render_eml, week_label

ROOT = Path(__file__).resolve().parents[1]


class ReportTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        store = SnapshotStore(os.path.join(tempfile.mkdtemp(), "s.sqlite"))
        cfg = load_config(ROOT / "clients" / "kaveri-home.json")
        run_week(cfg, store, fixtures=ROOT / "fixtures", week="week1", as_of="2026-12-19T07:00")
        cls.result = run_week(cfg, store, fixtures=ROOT / "fixtures", week="week2", as_of="2026-12-26T07:00")
        cls.html = render_html(cls.result)
        cls.text = render_text(cls.result)

    def test_week_label(self):
        self.assertEqual(week_label("2026-12-26T07:00"), "20 to 26 Dec 2026")

    def test_html_names_client_and_competitors(self):
        for s in ("Kaveri Home Appliances", "NovaKitchen", "UrbanBrew"):
            self.assertIn(s, self.html)

    def test_every_change_appears_with_its_evidence_link(self):
        for c in self.result.changes:
            self.assertIn(c.summary.replace("“", "&ldquo;").split("&ldquo;")[0][:30], self.html.replace("“", "&ldquo;"))
            for u in c.urls:
                self.assertIn(f'href="{u}"', self.html)

    def test_top_actions_section_lists_high_severity_only(self):
        top = self.html.split('id="act-on"')[1].split('id="all-changes"')[0]
        self.assertIn("AirFry Pro 5L", top)
        self.assertNotIn("Customer Support Associate", top)

    def test_skipped_pages_explained(self):
        self.assertIn("robots.txt", self.html)
        self.assertIn("bot check", self.html)

    def test_html_is_email_safe(self):
        self.assertNotIn("<script", self.html.lower())
        self.assertNotIn("<link", self.html.lower())

    def test_text_version(self):
        self.assertTrue(self.text.startswith("CompetitorSpy weekly report"))
        self.assertIn("https://novakitchen.example/products", self.text)

    def test_eml_is_multipart_and_addressed_to_client(self):
        msg = email.message_from_string(render_eml(self.result, sender="reports@competitorspy.example"))
        self.assertEqual(msg["To"], "owner@kaveri-home.example")
        self.assertIn("NovaKitchen", msg["Subject"])
        self.assertTrue(msg.is_multipart())


if __name__ == "__main__":
    unittest.main()


class HeadlineOrderTest(ReportTest):
    def test_price_cut_leads_the_week(self):
        self.assertEqual(self.result.changes[0].kind, "price_down")

    def test_headline_names_biggest_change_cleanly(self):
        from competitorspy.report import headline
        line = headline(self.result)
        self.assertIn("NovaKitchen cut AirFry Pro 5L", line)
        self.assertFalse(line.endswith("”."))

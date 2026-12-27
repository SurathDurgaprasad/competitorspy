import json, os, shutil, tempfile, unittest
from pathlib import Path
from competitorspy.cli import main

ROOT = Path(__file__).resolve().parents[1]


class RunAllTest(unittest.TestCase):
    def test_run_all_writes_one_report_per_client_and_a_summary(self):
        tmp = Path(tempfile.mkdtemp())
        clients = tmp / "clients"
        clients.mkdir()
        shutil.copy(ROOT / "clients" / "kaveri-home.json", clients / "a.json")
        db = str(tmp / "s.sqlite")
        for week, as_of in (("week1", "2026-12-19T07:00"), ("week2", "2026-12-26T07:00")):
            main(["run-all", "--clients-dir", str(clients), "--db", db, "--out", str(tmp / "out"),
                  "--as-of", as_of, "--fixtures-week", week])
        summary = json.loads((tmp / "out" / "run-summary-2026-12-26.json").read_text())
        self.assertEqual(summary["clients"][0]["changes"], 14)
        self.assertEqual(summary["clients"][0]["sent"], False)
        self.assertTrue((tmp / "out" / "report-kaveri-home-2026-12-26.html").exists())


if __name__ == "__main__":
    unittest.main()

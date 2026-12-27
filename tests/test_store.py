import tempfile, unittest, os
from competitorspy.store import SnapshotStore
from competitorspy.extract import PageData, Product


class StoreTest(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp()
        self.store = SnapshotStore(os.path.join(self.dir, "s.sqlite"))

    def test_latest_before_returns_previous_snapshot(self):
        p1 = PageData(url="u", products=[Product("A", "a", 10)])
        p2 = PageData(url="u", products=[Product("A", "a", 8)])
        self.store.save("acme", "rival", "u", "2026-12-19T07:00", "<h1>1</h1>", p1)
        self.store.save("acme", "rival", "u", "2026-12-26T07:00", "<h1>2</h1>", p2)
        prev = self.store.latest_before("acme", "u", "2026-12-26T07:00")
        self.assertEqual(prev.products[0].price, 10)
        self.assertIsNone(self.store.latest_before("acme", "u", "2026-12-19T07:00"))

    def test_snapshots_are_per_client(self):
        self.store.save("acme", "rival", "u", "2026-12-19T07:00", "x", PageData(url="u"))
        self.assertIsNone(self.store.latest_before("other", "u", "2027-01-01T00:00"))

    def test_resaving_same_time_replaces(self):
        self.store.save("acme", "r", "u", "2026-12-19T07:00", "x", PageData(url="u", title="one"))
        self.store.save("acme", "r", "u", "2026-12-19T07:00", "x", PageData(url="u", title="two"))
        self.assertEqual(self.store.count("acme"), 1)


if __name__ == "__main__":
    unittest.main()

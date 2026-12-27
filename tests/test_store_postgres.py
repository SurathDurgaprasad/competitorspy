"""Runs the store tests against Postgres when CS_TEST_DATABASE_URL is set."""
import os, unittest, uuid
from competitorspy.store import open_store
from competitorspy.extract import PageData, Product

URL = os.environ.get("CS_TEST_DATABASE_URL")


@unittest.skipUnless(URL, "set CS_TEST_DATABASE_URL to run Postgres tests")
class PostgresStoreTest(unittest.TestCase):
    def setUp(self):
        self.store = open_store(URL)
        self.client = "t-" + uuid.uuid4().hex[:8]

    def test_latest_before(self):
        self.store.save(self.client, "r", "u", "2026-12-19T07:00", "a", PageData(url="u", products=[Product("A", "a", 10)]))
        self.store.save(self.client, "r", "u", "2026-12-26T07:00", "b", PageData(url="u", products=[Product("A", "a", 8)]))
        self.assertEqual(self.store.latest_before(self.client, "u", "2026-12-26T07:00").products[0].price, 10)

    def test_resave_replaces(self):
        self.store.save(self.client, "r", "u", "2026-12-19T07:00", "x", PageData(url="u", title="one"))
        self.store.save(self.client, "r", "u", "2026-12-19T07:00", "x", PageData(url="u", title="two"))
        self.assertEqual(self.store.count(self.client), 1)
        self.assertEqual(self.store.latest_before(self.client, "u", "2027").title, "two")


class OpenStoreTest(unittest.TestCase):
    def test_path_opens_sqlite(self):
        import tempfile
        from competitorspy.store import SnapshotStore
        self.assertIsInstance(open_store(os.path.join(tempfile.mkdtemp(), "x.sqlite")), SnapshotStore)


if __name__ == "__main__":
    unittest.main()

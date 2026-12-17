import tempfile, unittest
from pathlib import Path
import main

class FoundationTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        main.DB_PATH = Path(self.tmp.name) / "test.db"
        main.init_db()

    def tearDown(self):
        self.tmp.cleanup()

    def test_seeds_seven_worlds_and_five_pillars(self):
        self.assertEqual(len(main.rows("SELECT * FROM worlds")), 7)
        self.assertEqual(len(main.PILLARS), 5)

    def test_approval_requires_human_decision(self):
        item = main.propose("Deploy update", "Publish a reviewed artifact")
        self.assertEqual(item["status"], "pending")
        self.assertIsNone(item["decided_at"])
        approved = main.decide(item["id"], "approved")
        self.assertEqual(approved["status"], "approved")
        self.assertIsNotNone(approved["decided_at"])

    def test_rejects_invalid_decision(self):
        with self.assertRaises(ValueError):
            main.decide("missing", "execute")

    def test_decision_is_single_use(self):
        item = main.propose("Sensitive operation", "Must be reviewed")
        self.assertIsNotNone(main.decide(item["id"], "rejected"))
        self.assertIsNone(main.decide(item["id"], "approved"))

    def test_event_ledger(self):
        event = main.log_event("test", "hello")
        self.assertEqual(event["message"], "hello")
        self.assertEqual(main.rows("SELECT * FROM events WHERE id=?", (event["id"],))[0]["kind"], "test")

if __name__ == "__main__":
    unittest.main()

import tempfile, unittest
from pathlib import Path
import main, meta_arbiter

class MetaArbiterTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        main.DB_PATH=Path(self.tmp.name)/"arbiter.db"
        main.init_db()
    def tearDown(self): self.tmp.cleanup()
    def test_deterministic_ranking_and_explanation(self):
        candidates=[
          {"source":"provider-b","answer":"Answer B","evidence":["ref-1"],"completeness":0.5},
          {"source":"provider-a","answer":"Answer A","evidence":["ref-1","ref-2","ref-3","ref-4","ref-5"],"completeness":1.0}]
        result=meta_arbiter.evaluate(candidates)
        self.assertEqual(result["ranking"][0]["source"],"provider-a")
        self.assertEqual(result["ranking"][0]["score"],100)
        self.assertFalse(result["external_ai_calls"])
        self.assertEqual(result,meta_arbiter.evaluate(candidates))
    def test_risk_flags_force_human_review(self):
        candidates=[
          {"source":"a","answer":"A","evidence":["x"],"completeness":1.0,"risk_flags":["unsafe"]},
          {"source":"b","answer":"B","evidence":["x"],"completeness":0.2}]
        self.assertEqual(meta_arbiter.evaluate(candidates)["status"],"human_review_required")
    def test_close_scores_require_review(self):
        candidates=[
          {"source":"a","answer":"A","evidence":["x"],"completeness":0.8},
          {"source":"b","answer":"B","evidence":["y"],"completeness":0.8}]
        self.assertEqual(meta_arbiter.evaluate(candidates)["status"],"human_review_required")
    def test_run_persists_and_is_tenant_scoped(self):
        candidates=[
          {"source":"a","answer":"A","evidence":["x"],"completeness":1.0},
          {"source":"b","answer":"B","evidence":["y"],"completeness":0.2}]
        run=meta_arbiter.create_run(main.connect,"tenant-a","tester",candidates)
        self.assertIsNotNone(meta_arbiter.get_run(main.connect,"tenant-a",run["id"]))
        self.assertIsNone(meta_arbiter.get_run(main.connect,"tenant-b",run["id"]))
        self.assertEqual(len(meta_arbiter.list_runs(main.connect,"tenant-a")),1)
        self.assertEqual(len(meta_arbiter.list_runs(main.connect,"tenant-b")),0)
    def test_validation_rejects_malformed_candidates(self):
        with self.assertRaisesRegex(ValueError,"candidate_count"):
            meta_arbiter.evaluate([{"source":"a","answer":"A"}])
        with self.assertRaisesRegex(ValueError,"completeness"):
            meta_arbiter.evaluate([{"source":"a","answer":"A","completeness":2},{"source":"b","answer":"B"}])
    def test_mode_validation(self):
        with self.assertRaisesRegex(ValueError,"unsupported_arbiter_mode"):
            meta_arbiter.create_run(main.connect,"tenant-a","tester",
              [{"source":"a","answer":"A"},{"source":"b","answer":"B"}],mode="live_ai")
if __name__=="__main__": unittest.main()

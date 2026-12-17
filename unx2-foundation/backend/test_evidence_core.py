import tempfile,unittest
from pathlib import Path
import main,evidence_core,artifact_vault,knowledge_graph
class EvidenceCoreTests(unittest.TestCase):
 def setUp(self):
  self.tmp=tempfile.TemporaryDirectory();main.DB_PATH=Path(self.tmp.name)/"evidence.db";main.init_db()
 def tearDown(self):self.tmp.cleanup()
 def source(self,tid="tenant-a"):return evidence_core.create_source(main.connect,tid,"alice",{"source_type":"paper","title":"Study A","source_class":"primary","reliability_label":"reviewed-by-user"})
 def claim(self,tid="tenant-a"):return evidence_core.create_claim(main.connect,tid,"alice","The measured value is 42.")
 def test_claim_unverified_hash(self):
  c=self.claim();self.assertEqual(c["status"],"unverified");self.assertEqual(len(c["claim_hash"]),64)
 def test_link_does_not_auto_verify_and_admin_review_audited(self):
  s=self.source();c=self.claim();x=evidence_core.add_link(main.connect,"tenant-a","alice",c["id"],s["id"],"supports")
  self.assertEqual(x["status"],"unverified")
  x=evidence_core.review_claim(main.connect,"tenant-a",c["id"],"admin","verified","Reviewed source and methodology.")
  self.assertEqual(x["status"],"verified");self.assertEqual(x["reviews"][-1]["reviewer"],"admin")
 def test_validation_requires_source(self):
  with self.assertRaisesRegex(ValueError,"claim_requires_source"):evidence_core.review_claim(main.connect,"tenant-a",self.claim()["id"],"admin","verified","No source.")
 def test_contradiction_flags_review_not_truth(self):
  s=self.source();s2=evidence_core.create_source(main.connect,"tenant-a","alice",{"source_type":"report","title":"Report B"});c=self.claim()
  evidence_core.add_link(main.connect,"tenant-a","alice",c["id"],s["id"],"supports")
  x=evidence_core.add_link(main.connect,"tenant-a","alice",c["id"],s2["id"],"contradicts")
  self.assertTrue(x["conflict_detected"]);self.assertEqual(x["status"],"review_required")
 def test_tenant_isolation(self):
  s=self.source();c=self.claim()
  with self.assertRaisesRegex(ValueError,"claim_not_found_in_tenant"):evidence_core.add_link(main.connect,"tenant-b","bob",c["id"],s["id"],"supports")
  self.assertIsNone(evidence_core.get_claim(main.connect,"tenant-b",c["id"]));self.assertEqual(evidence_core.list_sources(main.connect,"tenant-b"),[])
 def test_artifact_and_graph_refs_same_tenant(self):
  a=artifact_vault.create(main.connect,"tenant-a","alice","proof.md","Evidence","markdown")
  e=knowledge_graph.upsert_entity(main.connect,"tenant-a","paper","Study A");s=self.source();c=self.claim()
  with self.assertRaisesRegex(ValueError,"claim_not_found_in_tenant"):evidence_core.add_link(main.connect,"tenant-b","bob",c["id"],s["id"],"supports",artifact_id=a["id"])
  x=evidence_core.add_link(main.connect,"tenant-a","alice",c["id"],s["id"],"supports",artifact_id=a["id"],graph_entity_id=e["id"])
  self.assertEqual(x["links"][0]["artifact_id"],a["id"])
 def test_revocation_history_append_only(self):
  s=self.source();c=self.claim();evidence_core.add_link(main.connect,"tenant-a","alice",c["id"],s["id"],"supports")
  evidence_core.review_claim(main.connect,"tenant-a",c["id"],"admin","verified","Initial review.")
  x=evidence_core.review_claim(main.connect,"tenant-a",c["id"],"admin","revoked","New evidence invalidated review.")
  self.assertEqual(x["status"],"revoked");self.assertEqual(len(x["reviews"]),2)
 def test_invalid_source_class(self):
  with self.assertRaisesRegex(ValueError,"invalid_source_class"):evidence_core.create_source(main.connect,"tenant-a","alice",{"source_type":"web","title":"Bad","source_class":"absolute-truth"})
if __name__=="__main__":unittest.main()

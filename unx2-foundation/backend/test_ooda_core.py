import tempfile,unittest
from pathlib import Path
import main,ooda_core,evidence_core,artifact_vault
class OODATests(unittest.TestCase):
 def setUp(self):
  self.tmp=tempfile.TemporaryDirectory();main.DB_PATH=Path(self.tmp.name)/"t.db";main.init_db()
 def tearDown(self):self.tmp.cleanup()
 def data(self,**kw):
  d={"observation":{"signals":["queue=4"]},"orientation":{"context":"within threshold"},"decision":"Investigate trend","proposed_action":"Prepare report"};d.update(kw);return d
 def test_cycle_awaits_human_approval(self):
  c=ooda_core.create_cycle(main.connect,"tenant-a","alice",self.data());self.assertEqual(c["status"],"awaiting_approval");self.assertEqual(c["execution"],"not_started")
  a=main.propose("OODA: "+c["decision"],c["proposed_action"],"tenant-a");ooda_core.attach_approval(main.connect,"tenant-a",c["id"],a["id"])
  main.decide(a["id"],"approved","tenant-a");ooda_core.set_approval_result(main.connect,"tenant-a",a["id"],"approved")
  c=ooda_core.get_cycle(main.connect,"tenant-a",c["id"]);self.assertEqual(c["status"],"approved_for_supervised_execution");self.assertEqual(c["execution"],"not_started")
 def test_rejected_cycle(self):
  c=ooda_core.create_cycle(main.connect,"tenant-a","alice",self.data());a=main.propose("OODA",c["proposed_action"],"tenant-a");ooda_core.attach_approval(main.connect,"tenant-a",c["id"],a["id"]);main.decide(a["id"],"rejected","tenant-a");ooda_core.set_approval_result(main.connect,"tenant-a",a["id"],"rejected");self.assertEqual(ooda_core.get_cycle(main.connect,"tenant-a",c["id"])["status"],"rejected")
 def test_evidence_reference_tenant_scoped(self):
  claim=evidence_core.create_claim(main.connect,"tenant-a","alice","Claim")
  self.assertEqual(ooda_core.create_cycle(main.connect,"tenant-a","alice",self.data(evidence_claim_ids=[claim["id"]]))["evidence_claim_ids"],[claim["id"]])
  with self.assertRaisesRegex(ValueError,"evidence_claim_not_found"):ooda_core.create_cycle(main.connect,"tenant-b","bob",self.data(evidence_claim_ids=[claim["id"]]))
 def test_artifact_reference_tenant_scoped(self):
  a=artifact_vault.create(main.connect,"tenant-a","alice","x.md","proof","markdown")
  with self.assertRaisesRegex(ValueError,"artifact_not_found"):ooda_core.create_cycle(main.connect,"tenant-b","bob",self.data(artifact_id=a["id"]))
 def test_invalid_input(self):
  with self.assertRaisesRegex(ValueError,"decision_required"):ooda_core.create_cycle(main.connect,"tenant-a","alice",self.data(decision=""))
  with self.assertRaisesRegex(ValueError,"observation_must_be_object"):ooda_core.create_cycle(main.connect,"tenant-a","alice",self.data(observation=[]))
 def test_tenant_read_isolation(self):
  c=ooda_core.create_cycle(main.connect,"tenant-a","alice",self.data());self.assertIsNone(ooda_core.get_cycle(main.connect,"tenant-b",c["id"]));self.assertEqual(ooda_core.list_cycles(main.connect,"tenant-b"),[])
if __name__=="__main__":unittest.main()

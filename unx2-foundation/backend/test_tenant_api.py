import os, tempfile, unittest
from pathlib import Path
import main, runtime_core, security_core, tenant_core

class TenantIsolationTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        main.DB_PATH=Path(self.tmp.name)/"tenant.db"
        os.environ["UNX2_AUTH_SECRET"]="x"*40
        main.init_db()
        with main.connect() as db:
            db.execute("INSERT INTO organizations(id,name) VALUES(?,?)",("tenant-b","Organization B"))
            db.execute("INSERT INTO auth_users(username,password_hash,role,tenant_id) VALUES(?,?,?,?)",("alice",security_core.hash_password("Correct-Horse-Battery-42"),"admin",tenant_core.DEFAULT_TENANT))
            db.execute("INSERT INTO auth_users(username,password_hash,role,tenant_id) VALUES(?,?,?,?)",("bob",security_core.hash_password("Correct-Horse-Battery-43"),"admin","tenant-b"))
            db.execute("INSERT INTO tenant_memberships(username,tenant_id,role) VALUES(?,?,?)",("alice",tenant_core.DEFAULT_TENANT,"admin"))
            db.execute("INSERT INTO tenant_memberships(username,tenant_id,role) VALUES(?,?,?)",("bob","tenant-b","admin"))
    def tearDown(self):
        self.tmp.cleanup()
        os.environ.pop("UNX2_AUTH_SECRET",None)
    def test_token_cannot_select_unowned_tenant(self):
        token=security_core.issue_token({"username":"alice","role":"admin"},"x"*40)
        handler=object.__new__(main.Handler)
        handler.headers={"Authorization":"Bearer "+token,"X-UNX2-Tenant":"tenant-b"}
        self.assertIsNone(handler.authorized())
    def test_membership_selects_owned_tenant(self):
        token=security_core.issue_token({"username":"alice","role":"admin"},"x"*40)
        handler=object.__new__(main.Handler)
        handler.headers={"Authorization":"Bearer "+token,"X-UNX2-Tenant":tenant_core.DEFAULT_TENANT}
        self.assertEqual(handler.authorized()["tenant_id"],tenant_core.DEFAULT_TENANT)
    def test_memory_isolation(self):
        runtime_core.store_memory(main.connect,"private A",tenant_id=tenant_core.DEFAULT_TENANT)
        runtime_core.store_memory(main.connect,"private B",tenant_id="tenant-b")
        self.assertEqual([x["content"] for x in runtime_core.list_memory(main.connect,tenant_id=tenant_core.DEFAULT_TENANT)],["private A"])
    def test_approval_decision_cannot_cross_tenant(self):
        approval=main.propose("Private approval","Only organization A",tenant_core.DEFAULT_TENANT)
        self.assertIsNone(main.decide(approval["id"],"approved","tenant-b"))
        still_pending=main.rows("SELECT * FROM approvals WHERE id=? AND tenant_id=?",(approval["id"],tenant_core.DEFAULT_TENANT))
        self.assertEqual(still_pending[0]["status"],"pending")

if __name__=="__main__": unittest.main()

import sqlite3, unittest
import tenant_core

class TenantSchemaTests(unittest.TestCase):
    def setUp(self):
        self.db=sqlite3.connect(":memory:")
        self.db.row_factory=sqlite3.Row
        self.db.executescript("""
        CREATE TABLE events(id TEXT PRIMARY KEY,kind TEXT,message TEXT,created_at TEXT);
        CREATE TABLE approvals(id TEXT PRIMARY KEY,title TEXT,detail TEXT,status TEXT,created_at TEXT,decided_at TEXT);
        CREATE TABLE memory(id TEXT PRIMARY KEY,namespace TEXT,content TEXT,tags_json TEXT,created_at TEXT);
        CREATE TABLE agents(id TEXT PRIMARY KEY,name TEXT,role TEXT,status TEXT,created_at TEXT);
        CREATE TABLE missions(id TEXT PRIMARY KEY,title TEXT,objective TEXT,status TEXT,approval_id TEXT,created_at TEXT);
        CREATE TABLE bus_events(id TEXT PRIMARY KEY,event_type TEXT,source TEXT,payload_json TEXT,created_at TEXT);
        CREATE TABLE auth_users(username TEXT PRIMARY KEY,password_hash TEXT,role TEXT);
        """)
        tenant_core.init_tenant_schema(self.db)
    def tearDown(self): self.db.close()
    def test_migration_adds_tenant_columns_and_default_org(self):
        self.assertIn("tenant_id",{r["name"] for r in self.db.execute("PRAGMA table_info(memory)")})
        self.assertIsNotNone(self.db.execute("SELECT id FROM organizations WHERE id=?",(tenant_core.DEFAULT_TENANT,)).fetchone())
    def test_membership_is_required(self):
        self.db.execute("INSERT INTO auth_users(username,password_hash,role,tenant_id) VALUES(?,?,?,?)",("alice","hash","admin",tenant_core.DEFAULT_TENANT))
        tenant_core.init_tenant_schema(self.db)
        self.assertEqual(tenant_core.require_membership(self.db,"alice",tenant_core.DEFAULT_TENANT),"admin")
        with self.assertRaises(PermissionError): tenant_core.require_membership(self.db,"alice","tenant-other")
    def test_scoped_select_only_returns_requested_tenant(self):
        self.db.execute("INSERT INTO memory(id,namespace,content,tags_json,created_at,tenant_id) VALUES(?,?,?,?,?,?)",("a","n","A","[]","2026-01-01","tenant-a"))
        self.db.execute("INSERT INTO memory(id,namespace,content,tags_json,created_at,tenant_id) VALUES(?,?,?,?,?,?)",("b","n","B","[]","2026-01-02","tenant-b"))
        self.assertEqual([r["id"] for r in tenant_core.scoped_select(self.db,"memory","tenant-a")],["a"])
    def test_unknown_table_is_rejected(self):
        with self.assertRaises(ValueError): tenant_core.scoped_select(self.db,"auth_users","tenant-a")

if __name__=="__main__": unittest.main()

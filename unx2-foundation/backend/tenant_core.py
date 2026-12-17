"""UNX2 organization registry, membership checks and tenant-scoped query helpers."""
import sqlite3

TENANT_TABLES=("events","approvals","memory","agents","missions","bus_events","graph_entities","graph_relations")
DEFAULT_TENANT="tenant-default"

def init_tenant_schema(db):
    db.execute("""CREATE TABLE IF NOT EXISTS organizations(
      id TEXT PRIMARY KEY,name TEXT NOT NULL,created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP)""")
    db.execute("INSERT OR IGNORE INTO organizations(id,name) VALUES(?,?)",(DEFAULT_TENANT,"UNX2 Default Organization"))
    db.execute("""CREATE TABLE IF NOT EXISTS tenant_memberships(
      username TEXT NOT NULL,tenant_id TEXT NOT NULL,role TEXT NOT NULL,
      created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
      PRIMARY KEY(username,tenant_id),
      FOREIGN KEY(tenant_id) REFERENCES organizations(id))""")
    for table in TENANT_TABLES:
        columns={row["name"] for row in db.execute("PRAGMA table_info("+table+")")}
        if "tenant_id" not in columns:
            db.execute("ALTER TABLE "+table+" ADD COLUMN tenant_id TEXT NOT NULL DEFAULT 'tenant-default'")
        db.execute("CREATE INDEX IF NOT EXISTS idx_"+table+"_tenant ON "+table+"(tenant_id)")
    auth_columns={row["name"] for row in db.execute("PRAGMA table_info(auth_users)")}
    if "tenant_id" not in auth_columns:
        db.execute("ALTER TABLE auth_users ADD COLUMN tenant_id TEXT NOT NULL DEFAULT 'tenant-default'")
    db.execute("CREATE INDEX IF NOT EXISTS idx_auth_users_tenant ON auth_users(tenant_id)")
    db.execute("""INSERT OR IGNORE INTO tenant_memberships(username,tenant_id,role)
      SELECT username,tenant_id,role FROM auth_users""")

def user_tenants(db,username):
    return [dict(row) for row in db.execute(
      "SELECT tenant_id,role FROM tenant_memberships WHERE username=? ORDER BY tenant_id",(username,))]

def require_membership(db,username,tenant_id):
    row=db.execute("SELECT role FROM tenant_memberships WHERE username=? AND tenant_id=?",(username,tenant_id)).fetchone()
    if row is None: raise PermissionError("tenant_access_denied")
    return row["role"]

def scoped_select(db,table,tenant_id,order_by="created_at DESC",limit=100):
    if table not in TENANT_TABLES: raise ValueError("table_not_tenant_scoped")
    if not isinstance(tenant_id,str) or not tenant_id: raise ValueError("tenant_id_required")
    allowed_order={"created_at DESC","created_at ASC","id ASC","id DESC"}
    if order_by not in allowed_order: raise ValueError("unsupported_order_by")
    limit=max(1,min(int(limit),500))
    return db.execute("SELECT * FROM "+table+" WHERE tenant_id=? ORDER BY "+order_by+" LIMIT ?",(tenant_id,limit)).fetchall()

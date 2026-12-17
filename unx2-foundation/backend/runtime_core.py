"""LÉVIATHAN Ω runtime primitives. Deterministic, local-only, no AI provider calls."""
from __future__ import annotations
import json, uuid
import neural_bus
from datetime import datetime, timezone

def utcnow():
    return datetime.now(timezone.utc).isoformat()

def ident(prefix):
    return prefix + "-" + uuid.uuid4().hex[:12]

def init_schema(db):
    db.executescript("""
    CREATE TABLE IF NOT EXISTS memory(id TEXT PRIMARY KEY,namespace TEXT NOT NULL,content TEXT NOT NULL,tags_json TEXT NOT NULL,created_at TEXT NOT NULL);
    CREATE TABLE IF NOT EXISTS agents(id TEXT PRIMARY KEY,name TEXT NOT NULL,role TEXT NOT NULL,status TEXT NOT NULL,created_at TEXT NOT NULL);
    CREATE TABLE IF NOT EXISTS missions(id TEXT PRIMARY KEY,title TEXT NOT NULL,objective TEXT NOT NULL,status TEXT NOT NULL,approval_id TEXT,created_at TEXT NOT NULL);
    CREATE TABLE IF NOT EXISTS bus_events(id TEXT PRIMARY KEY,event_type TEXT NOT NULL,source TEXT NOT NULL,payload_json TEXT NOT NULL,created_at TEXT NOT NULL);
    CREATE INDEX IF NOT EXISTS idx_memory_namespace ON memory(namespace,created_at);
    CREATE INDEX IF NOT EXISTS idx_bus_created ON bus_events(created_at);
    """)
    neural_bus.init_schema(db)

def store_memory(connect, content, namespace="shared", tags=None, tenant_id="tenant-default"):
    if not isinstance(content,str) or not content.strip(): raise ValueError("content is required")
    if not isinstance(namespace,str) or not namespace.strip(): raise ValueError("namespace is required")
    tags = tags if isinstance(tags,list) else []
    item={"id":ident("mem"),"namespace":namespace[:80],"content":content[:10000],"tags":tags[:20],"created_at":utcnow(),"tenant_id":tenant_id}
    with connect() as db:
        db.execute("INSERT INTO memory(id,namespace,content,tags_json,created_at,tenant_id) VALUES(?,?,?,?,?,?)",(item["id"],item["namespace"],item["content"],json.dumps(item["tags"]),item["created_at"],tenant_id))
    return item

def list_memory(connect, namespace=None, tenant_id="tenant-default"):
    with connect() as db:
        if namespace:
            rows=db.execute("SELECT * FROM memory WHERE namespace=? AND tenant_id=? ORDER BY created_at DESC LIMIT 100",(namespace,tenant_id)).fetchall()
        else:
            rows=db.execute("SELECT * FROM memory WHERE tenant_id=? ORDER BY created_at DESC LIMIT 100",(tenant_id,)).fetchall()
    return [{"id":r["id"],"namespace":r["namespace"],"content":r["content"],"tags":json.loads(r["tags_json"]),"created_at":r["created_at"],"tenant_id":r["tenant_id"]} for r in rows]

def register_agent(connect,name,role="worker",tenant_id="tenant-default"):
    item={"id":ident("agt"),"name":name[:100],"role":role[:60],"status":"registered","created_at":utcnow(),"tenant_id":tenant_id}
    with connect() as db: db.execute("INSERT INTO agents(id,name,role,status,created_at,tenant_id) VALUES(?,?,?,?,?,?)",(item["id"],item["name"],item["role"],item["status"],item["created_at"],tenant_id))
    return item

def list_agents(connect,tenant_id="tenant-default"):
    with connect() as db: rows=db.execute("SELECT * FROM agents WHERE tenant_id=? ORDER BY created_at DESC",(tenant_id,)).fetchall()
    return [dict(r) for r in rows]

def create_mission(connect,title,objective,tenant_id="tenant-default"):
    item={"id":ident("msn"),"title":title[:160],"objective":objective[:2000],"status":"awaiting_approval","approval_id":None,"created_at":utcnow(),"tenant_id":tenant_id}
    with connect() as db: db.execute("INSERT INTO missions(id,title,objective,status,approval_id,created_at,tenant_id) VALUES(?,?,?,?,?,?,?)",(item["id"],item["title"],item["objective"],item["status"],item["approval_id"],item["created_at"],tenant_id))
    return item

def attach_approval(connect,mission_id,approval_id,tenant_id="tenant-default"):
    with connect() as db: db.execute("UPDATE missions SET approval_id=? WHERE id=? AND tenant_id=?",(approval_id,mission_id,tenant_id))

def get_mission(connect,mission_id,tenant_id="tenant-default"):
    with connect() as db: row=db.execute("SELECT * FROM missions WHERE id=? AND tenant_id=?",(mission_id,tenant_id)).fetchone()
    return dict(row) if row else None

def list_missions(connect,tenant_id="tenant-default"):
    with connect() as db: rows=db.execute("SELECT * FROM missions WHERE tenant_id=? ORDER BY created_at DESC LIMIT 100",(tenant_id,)).fetchall()
    return [dict(r) for r in rows]

def publish(connect,event_type,payload,source="unknown",tenant_id="tenant-default"):
    item={"id":ident("bus"),"event_type":str(event_type)[:100],"source":str(source)[:100],"payload":payload,"created_at":utcnow(),"tenant_id":tenant_id}
    with connect() as db:
        db.execute("INSERT INTO bus_events(id,event_type,source,payload_json,created_at,tenant_id) VALUES(?,?,?,?,?,?)",(item["id"],item["event_type"],item["source"],json.dumps(item["payload"]),item["created_at"],tenant_id))
        neural_bus.enqueue(db,tenant_id,item)
    neural_bus.dispatch_pending(connect)
    return item

def list_bus_events(connect,limit=100,tenant_id="tenant-default"):
    with connect() as db: rows=db.execute("SELECT * FROM bus_events WHERE tenant_id=? ORDER BY created_at DESC LIMIT ?",(tenant_id,max(1,min(int(limit),500)))).fetchall()
    return [{"id":r["id"],"event_type":r["event_type"],"source":r["source"],"payload":json.loads(r["payload_json"]),"created_at":r["created_at"],"tenant_id":r["tenant_id"]} for r in rows]

"""Tenant-aware durable outbox and optional Redis Streams transport.

SQLite remains the local source of truth. Redis is an optional transport; no
message is considered delivered until XADD succeeds and the outbox row updates.
"""
from __future__ import annotations
import json, os, uuid
from datetime import datetime, timezone

def utcnow():
    return datetime.now(timezone.utc).isoformat()

def init_schema(db):
    db.executescript("""
    CREATE TABLE IF NOT EXISTS bus_outbox(
      id TEXT PRIMARY KEY, tenant_id TEXT NOT NULL, stream_key TEXT NOT NULL,
      payload_json TEXT NOT NULL, status TEXT NOT NULL DEFAULT 'pending',
      attempts INTEGER NOT NULL DEFAULT 0, created_at TEXT NOT NULL,
      delivered_at TEXT, last_error TEXT
    );
    CREATE INDEX IF NOT EXISTS idx_bus_outbox_pending
      ON bus_outbox(status,created_at);
    """)

def enqueue(db, tenant_id, event):
    if not isinstance(tenant_id,str) or not tenant_id:
        raise ValueError("tenant_id_required")
    event_id="out-"+uuid.uuid4().hex
    stream_key="unx2:tenant:"+tenant_id+":events"
    envelope={"id":event_id,"tenant_id":tenant_id,"event":event}
    db.execute(
      "INSERT INTO bus_outbox(id,tenant_id,stream_key,payload_json,status,created_at) VALUES(?,?,?,?,?,?)",
      (event_id,tenant_id,stream_key,json.dumps(envelope,separators=(",",":")),"pending",utcnow()))
    return event_id

def dispatch_pending(connect, redis_url=None, client=None, limit=100):
    """Attempt pending delivery. Returns counts; never raises on absent Redis."""
    redis_url=redis_url or os.getenv("UNX2_REDIS_URL")
    if client is None:
        if not redis_url:
            return {"status":"local_only","delivered":0,"pending":pending_count(connect)}
        try:
            import redis
            client=redis.Redis.from_url(redis_url,decode_responses=True,
                                        socket_connect_timeout=2,socket_timeout=2)
            client.ping()
        except Exception as exc:
            return {"status":"redis_unavailable","delivered":0,"pending":pending_count(connect),
                    "error":type(exc).__name__}
    with connect() as db:
        batch=db.execute(
          "SELECT id,stream_key,payload_json FROM bus_outbox WHERE status='pending' ORDER BY created_at LIMIT ?",
          (max(1,min(int(limit),500)),)).fetchall()
    delivered=0
    for row in batch:
        try:
            client.xadd(row["stream_key"],{"envelope":row["payload_json"]},maxlen=10000, approximate=True)
            with connect() as db:
                db.execute("UPDATE bus_outbox SET status='delivered',delivered_at=?,attempts=attempts+1,last_error=NULL WHERE id=? AND status='pending'",
                           (utcnow(),row["id"]))
            delivered+=1
        except Exception as exc:
            with connect() as db:
                db.execute("UPDATE bus_outbox SET attempts=attempts+1,last_error=? WHERE id=?",
                           (type(exc).__name__[:120],row["id"]))
    return {"status":"connected","delivered":delivered,"pending":pending_count(connect)}

def pending_count(connect):
    with connect() as db:
        return db.execute("SELECT COUNT(*) FROM bus_outbox WHERE status='pending'").fetchone()[0]

def status(connect):
    with connect() as db:
        counts={r["status"]:r["n"] for r in db.execute(
          "SELECT status,COUNT(*) AS n FROM bus_outbox GROUP BY status").fetchall()}
    configured=bool(os.getenv("UNX2_REDIS_URL"))
    return {"transport":"redis-streams" if configured else "sqlite-outbox",
            "redis_configured":configured,"pending":counts.get("pending",0),
            "delivered":counts.get("delivered",0)}

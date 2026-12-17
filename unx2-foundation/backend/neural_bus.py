"""Tenant-aware durable outbox and optional Redis Streams transport."""
from __future__ import annotations
import json, os, uuid
from datetime import datetime, timezone, timedelta

MAX_ATTEMPTS=12
MAX_BACKOFF_SECONDS=300

def utcnow():
    return datetime.now(timezone.utc).isoformat()

def init_schema(db):
    db.executescript("""
    CREATE TABLE IF NOT EXISTS bus_outbox(
      id TEXT PRIMARY KEY, tenant_id TEXT NOT NULL, stream_key TEXT NOT NULL,
      payload_json TEXT NOT NULL, status TEXT NOT NULL DEFAULT 'pending',
      attempts INTEGER NOT NULL DEFAULT 0, created_at TEXT NOT NULL,
      delivered_at TEXT, last_error TEXT, next_attempt_at TEXT,
      dead_letter_at TEXT
    );
    CREATE INDEX IF NOT EXISTS idx_bus_outbox_pending
      ON bus_outbox(status,next_attempt_at,created_at);
    """)
    columns={row["name"] for row in db.execute("PRAGMA table_info(bus_outbox)")}
    if "next_attempt_at" not in columns:
        db.execute("ALTER TABLE bus_outbox ADD COLUMN next_attempt_at TEXT")
    if "dead_letter_at" not in columns:
        db.execute("ALTER TABLE bus_outbox ADD COLUMN dead_letter_at TEXT")

def enqueue(db, tenant_id, event):
    if not isinstance(tenant_id,str) or not tenant_id:
        raise ValueError("tenant_id_required")
    event_id="out-"+uuid.uuid4().hex
    stream_key="unx2:tenant:"+tenant_id+":events"
    envelope={"id":event_id,"tenant_id":tenant_id,"event":event}
    db.execute(
      "INSERT INTO bus_outbox(id,tenant_id,stream_key,payload_json,status,created_at,next_attempt_at) VALUES(?,?,?,?,?,?,?)",
      (event_id,tenant_id,stream_key,json.dumps(envelope,separators=(",",":")),"pending",utcnow(),utcnow()))
    return event_id

def dispatch_pending(connect, redis_url=None, client=None, limit=100):
    """Dispatch due messages. Redis acceptance precedes SQLite acknowledgement."""
    redis_url=redis_url or os.getenv("UNX2_REDIS_URL")
    if client is None:
        if not redis_url:
            return {"status":"local_only","delivered":0,"pending":pending_count(connect),
                    "dead_letter":dead_letter_count(connect)}
        try:
            import redis
            client=redis.Redis.from_url(redis_url,decode_responses=True,
                                        socket_connect_timeout=2,socket_timeout=2)
            client.ping()
        except Exception as exc:
            return {"status":"redis_unavailable","delivered":0,"pending":pending_count(connect),
                    "dead_letter":dead_letter_count(connect),"error":type(exc).__name__}
    with connect() as db:
        batch=db.execute(
          """SELECT id,stream_key,payload_json,attempts FROM bus_outbox
             WHERE status='pending' AND (next_attempt_at IS NULL OR next_attempt_at<=?)
             ORDER BY created_at LIMIT ?""",
          (utcnow(),max(1,min(int(limit),500)))).fetchall()
    delivered=0
    for row in batch:
        try:
            client.xadd(row["stream_key"],{"envelope":row["payload_json"]},maxlen=10000,approximate=True)
            with connect() as db:
                db.execute("""UPDATE bus_outbox SET status='delivered',delivered_at=?,
                  attempts=attempts+1,last_error=NULL,next_attempt_at=NULL
                  WHERE id=? AND status='pending'""",(utcnow(),row["id"]))
            delivered+=1
        except Exception as exc:
            attempts=int(row["attempts"])+1
            dead=attempts>=MAX_ATTEMPTS
            delay=min(2**min(attempts,9),MAX_BACKOFF_SECONDS)
            retry_at=(datetime.now(timezone.utc)+timedelta(seconds=delay)).isoformat()
            with connect() as db:
                db.execute("""UPDATE bus_outbox SET attempts=?,last_error=?,status=?,
                  next_attempt_at=?,dead_letter_at=? WHERE id=? AND status='pending'""",
                  (attempts,type(exc).__name__[:120],"dead_letter" if dead else "pending",
                   None if dead else retry_at,utcnow() if dead else None,row["id"]))
    return {"status":"connected","delivered":delivered,"pending":pending_count(connect),
            "dead_letter":dead_letter_count(connect)}

def pending_count(connect):
    with connect() as db:
        return db.execute("SELECT COUNT(*) FROM bus_outbox WHERE status='pending'").fetchone()[0]

def dead_letter_count(connect):
    with connect() as db:
        return db.execute("SELECT COUNT(*) FROM bus_outbox WHERE status='dead_letter'").fetchone()[0]

def status(connect, tenant_id=None):
    where=" WHERE tenant_id=?" if tenant_id else ""
    params=(tenant_id,) if tenant_id else ()
    with connect() as db:
        counts={r["status"]:r["n"] for r in db.execute(
          "SELECT status,COUNT(*) AS n FROM bus_outbox"+where+" GROUP BY status",params).fetchall()}
        oldest=db.execute("SELECT MIN(created_at) FROM bus_outbox WHERE status='pending'"+(" AND tenant_id=?" if tenant_id else ""),params).fetchone()[0]
    configured=bool(os.getenv("UNX2_REDIS_URL"))
    return {"transport":"redis-streams" if configured else "sqlite-outbox",
            "redis_configured":configured,"pending":counts.get("pending",0),
            "delivered":counts.get("delivered",0),"dead_letter":counts.get("dead_letter",0),
            "oldest_pending_at":oldest}

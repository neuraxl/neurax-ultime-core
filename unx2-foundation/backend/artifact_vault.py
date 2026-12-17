"""Tenant-scoped immutable text artifact vault with SHA-256 integrity checks."""
from __future__ import annotations
import hashlib, json, uuid
from datetime import datetime, timezone

MAX_CONTENT_BYTES=8000
ALLOWED_FORMATS={"text","markdown","json"}

def now(): return datetime.now(timezone.utc).isoformat()
def init_schema(db):
    db.executescript("""
    CREATE TABLE IF NOT EXISTS artifacts(
      id TEXT PRIMARY KEY, tenant_id TEXT NOT NULL, name TEXT NOT NULL,
      version INTEGER NOT NULL, format TEXT NOT NULL, content TEXT NOT NULL,
      sha256 TEXT NOT NULL, created_by TEXT NOT NULL, created_at TEXT NOT NULL,
      metadata_json TEXT NOT NULL DEFAULT '{}',
      UNIQUE(tenant_id,name,version));
    CREATE INDEX IF NOT EXISTS idx_artifacts_tenant_created ON artifacts(tenant_id,created_at);
    """)

def _validate(name,content,fmt,metadata):
    if not isinstance(name,str) or not name.strip() or len(name)>160: raise ValueError("artifact_name_required")
    if not isinstance(content,str) or not content: raise ValueError("artifact_content_required")
    if len(content.encode("utf-8"))>MAX_CONTENT_BYTES: raise ValueError("artifact_content_too_large")
    if fmt not in ALLOWED_FORMATS: raise ValueError("unsupported_artifact_format")
    if not isinstance(metadata,dict): raise ValueError("artifact_metadata_must_be_object")
    encoded=json.dumps(metadata,ensure_ascii=False,separators=(",",":"))
    if len(encoded)>3000: raise ValueError("artifact_metadata_too_large")
    if fmt=="json":
        try: json.loads(content)
        except json.JSONDecodeError as exc: raise ValueError("artifact_json_invalid") from exc
    return name.strip(),content,fmt,encoded

def create(connect,tenant_id,created_by,name,content,fmt="text",metadata=None):
    name,content,fmt,metadata_json=_validate(name,content,fmt,metadata or {})
    digest=hashlib.sha256(content.encode("utf-8")).hexdigest()
    stamp=now()
    with connect() as db:
        row=db.execute("SELECT COALESCE(MAX(version),0)+1 AS next_version FROM artifacts WHERE tenant_id=? AND name=?",
                       (tenant_id,name)).fetchone()
        version=row["next_version"]
        aid="art-"+uuid.uuid4().hex[:12]
        db.execute("""INSERT INTO artifacts
          (id,tenant_id,name,version,format,content,sha256,created_by,created_at,metadata_json)
          VALUES(?,?,?,?,?,?,?,?,?,?)""",
          (aid,tenant_id,name,version,fmt,content,digest,created_by,stamp,metadata_json))
    return {"id":aid,"tenant_id":tenant_id,"name":name,"version":version,"format":fmt,
            "sha256":digest,"created_by":created_by,"created_at":stamp,
            "metadata":json.loads(metadata_json),"integrity":"verified"}

def list_artifacts(connect,tenant_id,limit=100):
    limit=max(1,min(int(limit),200))
    with connect() as db:
        rows=db.execute("""SELECT id,tenant_id,name,version,format,sha256,created_by,created_at,metadata_json
          FROM artifacts WHERE tenant_id=? ORDER BY created_at DESC LIMIT ?""",(tenant_id,limit)).fetchall()
    return [{"id":r["id"],"tenant_id":r["tenant_id"],"name":r["name"],"version":r["version"],
      "format":r["format"],"sha256":r["sha256"],"created_by":r["created_by"],
      "created_at":r["created_at"],"metadata":json.loads(r["metadata_json"])} for r in rows]

def get(connect,tenant_id,artifact_id):
    with connect() as db:
        row=db.execute("SELECT * FROM artifacts WHERE id=? AND tenant_id=?",(artifact_id,tenant_id)).fetchone()
    if not row: return None
    content=row["content"]
    verified=hashlib.sha256(content.encode("utf-8")).hexdigest()==row["sha256"]
    return {"id":row["id"],"tenant_id":row["tenant_id"],"name":row["name"],"version":row["version"],
      "format":row["format"],"content":content,"sha256":row["sha256"],"integrity":"verified" if verified else "mismatch",
      "created_by":row["created_by"],"created_at":row["created_at"],
      "metadata":json.loads(row["metadata_json"])}

def verify(connect,tenant_id,artifact_id):
    item=get(connect,tenant_id,artifact_id)
    if not item: return None
    return {"id":item["id"],"sha256":item["sha256"],"integrity":item["integrity"]}

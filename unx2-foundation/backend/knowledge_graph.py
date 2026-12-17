"""Deterministic, tenant-isolated knowledge graph with SQLite as source of truth.

No AI extraction is performed. Neo4j synchronization is an optional future adapter.
"""
from __future__ import annotations
import json, re, uuid
from datetime import datetime, timezone

def now(): return datetime.now(timezone.utc).isoformat()
def ident(prefix): return prefix+"-"+uuid.uuid4().hex[:12]

def init_schema(db):
    db.executescript("""
    CREATE TABLE IF NOT EXISTS graph_entities(
      id TEXT PRIMARY KEY, tenant_id TEXT NOT NULL, entity_type TEXT NOT NULL,
      name TEXT NOT NULL, normalized_name TEXT NOT NULL, description TEXT NOT NULL DEFAULT '',
      properties_json TEXT NOT NULL DEFAULT '{}', source TEXT NOT NULL DEFAULT 'user',
      created_at TEXT NOT NULL, updated_at TEXT NOT NULL,
      UNIQUE(tenant_id,entity_type,normalized_name)
    );
    CREATE INDEX IF NOT EXISTS idx_graph_entities_tenant_name
      ON graph_entities(tenant_id,normalized_name);
    CREATE TABLE IF NOT EXISTS graph_relations(
      id TEXT PRIMARY KEY, tenant_id TEXT NOT NULL, source_entity_id TEXT NOT NULL,
      relation_type TEXT NOT NULL, target_entity_id TEXT NOT NULL,
      evidence TEXT NOT NULL DEFAULT '', source TEXT NOT NULL DEFAULT 'user',
      created_at TEXT NOT NULL,
      UNIQUE(tenant_id,source_entity_id,relation_type,target_entity_id),
      FOREIGN KEY(source_entity_id) REFERENCES graph_entities(id),
      FOREIGN KEY(target_entity_id) REFERENCES graph_entities(id)
    );
    CREATE INDEX IF NOT EXISTS idx_graph_relations_tenant_source
      ON graph_relations(tenant_id,source_entity_id);
    CREATE INDEX IF NOT EXISTS idx_graph_relations_tenant_target
      ON graph_relations(tenant_id,target_entity_id);
    """)

def _clean(value,limit,field):
    if not isinstance(value,str) or not value.strip(): raise ValueError(field+"_required")
    return value.strip()[:limit]

def upsert_entity(connect,tenant_id,entity_type,name,description="",properties=None,source="user"):
    entity_type=_clean(entity_type,80,"entity_type").lower()
    name=_clean(name,180,"name")
    normalized=re.sub(r"\s+"," ",name.casefold()).strip()
    if not isinstance(description,str): raise ValueError("description_invalid")
    if properties is None: properties={}
    if not isinstance(properties,dict): raise ValueError("properties_must_be_object")
    payload=json.dumps(properties,ensure_ascii=False,separators=(",",":"))
    if len(payload)>8000: raise ValueError("properties_too_large")
    source=_clean(source,160,"source")
    with connect() as db:
        row=db.execute("SELECT * FROM graph_entities WHERE tenant_id=? AND entity_type=? AND normalized_name=?",
                       (tenant_id,entity_type,normalized)).fetchone()
        if row:
            db.execute("""UPDATE graph_entities SET description=?,properties_json=?,source=?,updated_at=?
                          WHERE id=? AND tenant_id=?""",
                       (description[:2000],payload,source,now(),row["id"],tenant_id))
            entity_id=row["id"]
        else:
            entity_id=ident("ent"); stamp=now()
            db.execute("""INSERT INTO graph_entities
              (id,tenant_id,entity_type,name,normalized_name,description,properties_json,source,created_at,updated_at)
              VALUES(?,?,?,?,?,?,?,?,?,?)""",
              (entity_id,tenant_id,entity_type,name,normalized,description[:2000],payload,source,stamp,stamp))
        result=db.execute("SELECT * FROM graph_entities WHERE id=? AND tenant_id=?",(entity_id,tenant_id)).fetchone()
    return _entity(result)

def _entity(row):
    return {"id":row["id"],"tenant_id":row["tenant_id"],"entity_type":row["entity_type"],
            "name":row["name"],"description":row["description"],
            "properties":json.loads(row["properties_json"]),"source":row["source"],
            "created_at":row["created_at"],"updated_at":row["updated_at"]}

def list_entities(connect,tenant_id,query=None,limit=100):
    limit=max(1,min(int(limit),200))
    with connect() as db:
        if query:
            term="%"+str(query).strip()[:120]+"%"
            rows=db.execute("""SELECT * FROM graph_entities WHERE tenant_id=?
              AND (name LIKE ? OR description LIKE ? OR entity_type LIKE ?)
              ORDER BY updated_at DESC LIMIT ?""",(tenant_id,term,term,term,limit)).fetchall()
        else:
            rows=db.execute("SELECT * FROM graph_entities WHERE tenant_id=? ORDER BY updated_at DESC LIMIT ?",
                            (tenant_id,limit)).fetchall()
    return [_entity(r) for r in rows]

def add_relation(connect,tenant_id,source_entity_id,relation_type,target_entity_id,evidence="",source="user"):
    relation_type=_clean(relation_type,100,"relation_type").lower()
    source=_clean(source,160,"source")
    if not isinstance(evidence,str): raise ValueError("evidence_invalid")
    if source_entity_id==target_entity_id: raise ValueError("self_relation_not_allowed")
    with connect() as db:
        for entity_id in (source_entity_id,target_entity_id):
            exists=db.execute("SELECT 1 FROM graph_entities WHERE id=? AND tenant_id=?",
                              (entity_id,tenant_id)).fetchone()
            if not exists: raise ValueError("entity_not_found_in_tenant")
        row=db.execute("""SELECT * FROM graph_relations WHERE tenant_id=? AND source_entity_id=?
          AND relation_type=? AND target_entity_id=?""",
          (tenant_id,source_entity_id,relation_type,target_entity_id)).fetchone()
        if row: return _relation(row)
        rid=ident("rel")
        db.execute("""INSERT INTO graph_relations
          (id,tenant_id,source_entity_id,relation_type,target_entity_id,evidence,source,created_at)
          VALUES(?,?,?,?,?,?,?,?)""",
          (rid,tenant_id,source_entity_id,relation_type,target_entity_id,evidence[:2000],source,now()))
        row=db.execute("SELECT * FROM graph_relations WHERE id=? AND tenant_id=?",(rid,tenant_id)).fetchone()
    return _relation(row)

def _relation(row):
    return {"id":row["id"],"tenant_id":row["tenant_id"],"source_entity_id":row["source_entity_id"],
            "relation_type":row["relation_type"],"target_entity_id":row["target_entity_id"],
            "evidence":row["evidence"],"source":row["source"],"created_at":row["created_at"]}

def list_relations(connect,tenant_id,entity_id=None,limit=200):
    limit=max(1,min(int(limit),500))
    with connect() as db:
        if entity_id:
            rows=db.execute("""SELECT * FROM graph_relations WHERE tenant_id=?
              AND (source_entity_id=? OR target_entity_id=?) ORDER BY created_at DESC LIMIT ?""",
              (tenant_id,entity_id,entity_id,limit)).fetchall()
        else:
            rows=db.execute("SELECT * FROM graph_relations WHERE tenant_id=? ORDER BY created_at DESC LIMIT ?",
                            (tenant_id,limit)).fetchall()
    return [_relation(r) for r in rows]

def neighborhood(connect,tenant_id,entity_id,limit=100):
    entity=None
    with connect() as db:
        row=db.execute("SELECT * FROM graph_entities WHERE id=? AND tenant_id=?",(entity_id,tenant_id)).fetchone()
        if row: entity=_entity(row)
    if entity is None: return None
    relations=list_relations(connect,tenant_id,entity_id,limit)
    ids={entity_id}
    for rel in relations: ids.add(rel["source_entity_id"]); ids.add(rel["target_entity_id"])
    placeholders=",".join("?" for _ in ids)
    with connect() as db:
        rows=db.execute("SELECT * FROM graph_entities WHERE tenant_id=? AND id IN ("+placeholders+")",
                         (tenant_id,*ids)).fetchall()
    return {"entity":entity,"entities":[_entity(r) for r in rows],"relations":relations}

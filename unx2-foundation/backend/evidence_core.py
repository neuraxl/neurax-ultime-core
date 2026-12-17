"""PHd Evidence Core Ω: deterministic, tenant-scoped provenance and human review."""
from __future__ import annotations
import hashlib, uuid
from datetime import datetime, timezone
def now(): return datetime.now(timezone.utc).isoformat()
def ident(p): return p+"-"+uuid.uuid4().hex[:12]
def txt(v,f,n=2000,required=True):
 if not isinstance(v,str) or (required and not v.strip()): raise ValueError(f+"_required")
 if len(v)>n: raise ValueError(f+"_too_long")
 return v.strip()
def init_schema(db):
 db.executescript("""
 CREATE TABLE IF NOT EXISTS evidence_sources(id TEXT PRIMARY KEY,tenant_id TEXT NOT NULL,source_type TEXT NOT NULL,title TEXT NOT NULL,locator TEXT NOT NULL DEFAULT '',publisher TEXT NOT NULL DEFAULT '',published_at TEXT,accessed_at TEXT NOT NULL,source_class TEXT NOT NULL,reliability_label TEXT NOT NULL DEFAULT 'unassessed',status TEXT NOT NULL DEFAULT 'active',created_by TEXT NOT NULL,created_at TEXT NOT NULL,notes TEXT NOT NULL DEFAULT '');
 CREATE INDEX IF NOT EXISTS idx_ev_sources_tenant ON evidence_sources(tenant_id,created_at);
 CREATE TABLE IF NOT EXISTS evidence_claims(id TEXT PRIMARY KEY,tenant_id TEXT NOT NULL,claim_text TEXT NOT NULL,claim_hash TEXT NOT NULL,status TEXT NOT NULL DEFAULT 'unverified',created_by TEXT NOT NULL,created_at TEXT NOT NULL,updated_at TEXT NOT NULL);
 CREATE INDEX IF NOT EXISTS idx_ev_claims_tenant ON evidence_claims(tenant_id,created_at);
 CREATE TABLE IF NOT EXISTS evidence_links(id TEXT PRIMARY KEY,tenant_id TEXT NOT NULL,claim_id TEXT NOT NULL,source_id TEXT NOT NULL,relation TEXT NOT NULL,rationale TEXT NOT NULL DEFAULT '',artifact_id TEXT,graph_entity_id TEXT,created_by TEXT NOT NULL,created_at TEXT NOT NULL,UNIQUE(tenant_id,claim_id,source_id,relation));
 CREATE INDEX IF NOT EXISTS idx_ev_links_claim ON evidence_links(tenant_id,claim_id);
 CREATE TABLE IF NOT EXISTS evidence_reviews(id TEXT PRIMARY KEY,tenant_id TEXT NOT NULL,claim_id TEXT NOT NULL,previous_status TEXT NOT NULL,new_status TEXT NOT NULL,decision TEXT NOT NULL,rationale TEXT NOT NULL,reviewer TEXT NOT NULL,created_at TEXT NOT NULL);
 CREATE INDEX IF NOT EXISTS idx_ev_reviews_claim ON evidence_reviews(tenant_id,claim_id,created_at);
 """)
def create_source(connect,tid,user,data):
 if not isinstance(data,dict): raise ValueError("source_object_required")
 st=txt(data.get("source_type"),"source_type",80).lower(); title=txt(data.get("title"),"title",240)
 locator=txt(data.get("locator",""),"locator",1000,False); publisher=txt(data.get("publisher",""),"publisher",240,False)
 cls=data.get("source_class","unknown")
 if cls not in {"primary","secondary","tertiary","unknown"}: raise ValueError("invalid_source_class")
 reliability=txt(data.get("reliability_label","unassessed"),"reliability_label",80); notes=txt(data.get("notes",""),"notes",2000,False)
 published=data.get("published_at")
 if published is not None and not isinstance(published,str): raise ValueError("published_at_invalid")
 sid=ident("src"); stamp=now()
 with connect() as db: db.execute("INSERT INTO evidence_sources VALUES(?,?,?,?,?,?,?,?,?,?,'active',?,?,?)",(sid,tid,st,title,locator,publisher,published,stamp,cls,reliability,user,stamp,notes))
 return get_source(connect,tid,sid)
def get_source(connect,tid,sid):
 with connect() as db:r=db.execute("SELECT * FROM evidence_sources WHERE id=? AND tenant_id=?",(sid,tid)).fetchone()
 return dict(r) if r else None
def list_sources(connect,tid,limit=100):
 with connect() as db:rs=db.execute("SELECT * FROM evidence_sources WHERE tenant_id=? ORDER BY created_at DESC LIMIT ?",(tid,max(1,min(int(limit),200)))).fetchall()
 return [dict(x) for x in rs]
def create_claim(connect,tid,user,claim_text):
 claim=txt(claim_text,"claim_text",4000); cid=ident("clm"); stamp=now()
 with connect() as db:db.execute("INSERT INTO evidence_claims VALUES(?,?,?,?,?,?,?,?)",(cid,tid,claim,hashlib.sha256(claim.encode()).hexdigest(),"unverified",user,stamp,stamp))
 return get_claim(connect,tid,cid)
def get_claim(connect,tid,cid):
 with connect() as db:
  r=db.execute("SELECT * FROM evidence_claims WHERE id=? AND tenant_id=?",(cid,tid)).fetchone()
  if not r:return None
  c=dict(r)
  links=db.execute("SELECT l.*,s.title AS source_title,s.source_type,s.source_class,s.reliability_label,s.status AS source_status FROM evidence_links l JOIN evidence_sources s ON s.id=l.source_id AND s.tenant_id=l.tenant_id WHERE l.tenant_id=? AND l.claim_id=? ORDER BY l.created_at",(tid,cid)).fetchall()
  reviews=db.execute("SELECT * FROM evidence_reviews WHERE tenant_id=? AND claim_id=? ORDER BY created_at",(tid,cid)).fetchall()
 c["links"]=[dict(x) for x in links];c["reviews"]=[dict(x) for x in reviews]
 rel={x["relation"] for x in links};c["conflict_detected"]="supports" in rel and "contradicts" in rel
 return c
def list_claims(connect,tid,limit=100):
 with connect() as db:rs=db.execute("SELECT id FROM evidence_claims WHERE tenant_id=? ORDER BY created_at DESC LIMIT ?",(tid,max(1,min(int(limit),200)))).fetchall()
 return [get_claim(connect,tid,x["id"]) for x in rs]
def add_link(connect,tid,user,cid,sid,relation,rationale="",artifact_id=None,graph_entity_id=None):
 if relation not in {"supports","contradicts","context"}:raise ValueError("invalid_evidence_relation")
 rationale=txt(rationale,"rationale",2000,False)
 with connect() as db:
  if not db.execute("SELECT 1 FROM evidence_claims WHERE id=? AND tenant_id=?",(cid,tid)).fetchone():raise ValueError("claim_not_found_in_tenant")
  s=db.execute("SELECT status FROM evidence_sources WHERE id=? AND tenant_id=?",(sid,tid)).fetchone()
  if not s:raise ValueError("source_not_found_in_tenant")
  if s["status"]!="active":raise ValueError("source_not_active")
 if artifact_id:
  import artifact_vault
  a=artifact_vault.get(connect,tid,artifact_id)
  if not a:raise ValueError("artifact_not_found_or_cross_tenant")
  if a["integrity"]!="verified":raise ValueError("artifact_integrity_mismatch")
 if graph_entity_id:
  import knowledge_graph
  if not any(x["id"]==graph_entity_id for x in knowledge_graph.list_entities(connect,tid,limit=200)):raise ValueError("graph_entity_not_found_in_tenant")
 lid=ident("evl");stamp=now()
 with connect() as db:
  db.execute("INSERT INTO evidence_links VALUES(?,?,?,?,?,?,?,?,?,?)",(lid,tid,cid,sid,relation,rationale,artifact_id,graph_entity_id,user,stamp))
  rel={x["relation"] for x in db.execute("SELECT relation FROM evidence_links WHERE tenant_id=? AND claim_id=?",(tid,cid)).fetchall()}
  if "supports" in rel and "contradicts" in rel:db.execute("UPDATE evidence_claims SET status='review_required',updated_at=? WHERE id=? AND tenant_id=? AND status='unverified'",(stamp,cid,tid))
 return get_claim(connect,tid,cid)
def review_claim(connect,tid,cid,reviewer,decision,rationale):
 if decision not in {"verified","contradicted","revoked","unverified"}:raise ValueError("invalid_review_decision")
 rationale=txt(rationale,"review_rationale",3000)
 with connect() as db:
  r=db.execute("SELECT status FROM evidence_claims WHERE id=? AND tenant_id=?",(cid,tid)).fetchone()
  if not r:return None
  count=db.execute("SELECT COUNT(*) FROM evidence_links WHERE tenant_id=? AND claim_id=?",(tid,cid)).fetchone()[0]
  if decision in {"verified","contradicted"} and count==0:raise ValueError("claim_requires_source_before_validation")
  stamp=now();db.execute("UPDATE evidence_claims SET status=?,updated_at=? WHERE id=? AND tenant_id=?",(decision,stamp,cid,tid))
  db.execute("INSERT INTO evidence_reviews VALUES(?,?,?,?,?,?,?,?,?)",(ident("rev"),tid,cid,r["status"],decision,decision,rationale,reviewer,stamp))
 return get_claim(connect,tid,cid)

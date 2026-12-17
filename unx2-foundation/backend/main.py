"""UNX2 Ω / LÉVIATHAN Core — tenant-scoped local-first control plane."""
from __future__ import annotations
import json, os, sqlite3, uuid
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlparse, parse_qs
import runtime_core, security_core, tenant_core, neural_bus, knowledge_graph, meta_arbiter, artifact_vault, evidence_core, ooda_core

ROOT=Path(__file__).resolve().parents[1]
DB_PATH=Path(os.getenv("UNX2_DB_PATH",ROOT/"data"/"unx2.db"))
WEB_ROOT=ROOT/"frontend"
PILLARS=[
 {"id":"phd","name":"PHd","purpose":"Recherche, preuves et validation scientifique","mode":"research"},
 {"id":"no-ai","name":"NO AI","purpose":"Calculs et règles déterministes sans modèle IA","mode":"deterministic"},
 {"id":"red-team","name":"RED TEAM","purpose":"Tests défensifs autorisés","mode":"authorized-security"},
 {"id":"artifact","name":"ARTIFACT","purpose":"Production et versionnement des livrables","mode":"production"},
 {"id":"ooda","name":"OODA","purpose":"Décision et opérations sous supervision","mode":"supervised-control"}]
WORLDS=[
 ("health","UNX2 HEALTH","Santé et services","planned"),
 ("finance","UNX2 FINANCE","Économie et comptabilité","planned"),
 ("creative","UNX2 CREATIVE","Art, musique et vidéo","planned"),
 ("academy","UNX2 ACADEMY","Éducation et recherche","planned"),
 ("security","UNX2 SECURITY","Horus, Sentinel et défense","planned"),
 ("world","UNX2 WORLD","Territoires, habitat et simulations","planned"),
 ("leviathan","LÉVIATHAN CORE","Orchestration et gouvernance","foundation")]

def now(): return datetime.now(timezone.utc).isoformat()
def connect():
 DB_PATH.parent.mkdir(parents=True,exist_ok=True)
 db=sqlite3.connect(DB_PATH); db.row_factory=sqlite3.Row
 return db

def init_db():
 with connect() as db:
  db.executescript("""
  CREATE TABLE IF NOT EXISTS worlds(id TEXT PRIMARY KEY,name TEXT NOT NULL,description TEXT NOT NULL,status TEXT NOT NULL);
  CREATE TABLE IF NOT EXISTS events(id TEXT PRIMARY KEY,kind TEXT NOT NULL,message TEXT NOT NULL,created_at TEXT NOT NULL);
  CREATE TABLE IF NOT EXISTS approvals(id TEXT PRIMARY KEY,title TEXT NOT NULL,detail TEXT NOT NULL,status TEXT NOT NULL,created_at TEXT NOT NULL,decided_at TEXT);
  """)
  runtime_core.init_schema(db)
  security_core.init_auth_schema(db)
  knowledge_graph.init_schema(db)
  meta_arbiter.init_schema(db)
  artifact_vault.init_schema(db)
  evidence_core.init_schema(db)
  ooda_core.init_schema(db)
  tenant_core.init_tenant_schema(db)
  security_core.bootstrap_admin(connect,os.getenv("UNX2_BOOTSTRAP_USER"),os.getenv("UNX2_BOOTSTRAP_PASSWORD"))
  for world in WORLDS: db.execute("INSERT OR IGNORE INTO worlds VALUES(?,?,?,?)",world)
  db.execute("INSERT OR IGNORE INTO events(id,kind,message,created_at,tenant_id) VALUES(?,?,?,?,?)",("evt-foundation","system","UNX2 Ω Foundation initialized",now(),tenant_core.DEFAULT_TENANT))

def rows(sql,params=()):
 with connect() as db: return [dict(r) for r in db.execute(sql,params).fetchall()]

def log_event(kind,message,tenant_id=tenant_core.DEFAULT_TENANT):
 item={"id":"evt-"+uuid.uuid4().hex[:12],"kind":str(kind)[:100],"message":str(message)[:500],"created_at":now(),"tenant_id":tenant_id}
 with connect() as db: db.execute("INSERT INTO events(id,kind,message,created_at,tenant_id) VALUES(?,?,?,?,?)",(item["id"],item["kind"],item["message"],item["created_at"],tenant_id))
 runtime_core.publish(connect,item["kind"],item["message"],source="control-plane",tenant_id=tenant_id)
 return item

def propose(title,detail,tenant_id=tenant_core.DEFAULT_TENANT):
 aid="apr-"+uuid.uuid4().hex[:12]
 with connect() as db: db.execute("INSERT INTO approvals(id,title,detail,status,created_at,decided_at,tenant_id) VALUES(?,?,?,?,?,NULL,?)",(aid,title[:160],detail[:1000],"pending",now(),tenant_id))
 log_event("ooda.proposal","Approval required: "+title,tenant_id)
 return rows("SELECT * FROM approvals WHERE id=? AND tenant_id=?",(aid,tenant_id))[0]

def decide(approval_id,decision,tenant_id=tenant_core.DEFAULT_TENANT):
 if decision not in ("approved","rejected"): raise ValueError("Decision must be approved or rejected")
 with connect() as db:
  cur=db.execute("UPDATE approvals SET status=?,decided_at=? WHERE id=? AND tenant_id=? AND status='pending'",(decision,now(),approval_id,tenant_id))
  if cur.rowcount!=1: return None
  db.execute("UPDATE missions SET status=? WHERE approval_id=? AND tenant_id=? AND status='awaiting_approval'",("approved_for_supervised_execution" if decision=="approved" else "rejected",approval_id,tenant_id))
 log_event("approval."+decision,approval_id+" "+decision,tenant_id)
 ooda_core.set_approval_result(connect,tenant_id,approval_id,decision)
 return rows("SELECT * FROM approvals WHERE id=? AND tenant_id=?",(approval_id,tenant_id))[0]

class Handler(BaseHTTPRequestHandler):
 server_version="UNX2-Foundation/0.3"
 def send_json(self,payload,status=200):
  body=json.dumps(payload,ensure_ascii=False).encode()
  self.send_response(status); self.send_header("Content-Type","application/json; charset=utf-8")
  self.send_header("Content-Length",str(len(body))); self.send_header("Cache-Control","no-store")
  self.end_headers(); self.wfile.write(body)
 def body_json(self):
  length=int(self.headers.get("Content-Length","0"))
  if length>12000: raise ValueError("request_too_large")
  return json.loads(self.rfile.read(length) or b"{}")
 def authorized(self,write=False,admin=False):
  user=security_core.verify_bearer(self.headers.get("Authorization",""),os.getenv("UNX2_AUTH_SECRET",""))
  if not user: return None
  with connect() as db:
   memberships=tenant_core.user_tenants(db,user["username"])
   requested=self.headers.get("X-UNX2-Tenant")
   if requested:
    tenant_id=requested
   elif len(memberships)==1:
    tenant_id=memberships[0]["tenant_id"]
   else:
    return None
   try: role=tenant_core.require_membership(db,user["username"],tenant_id)
   except PermissionError: return None
  if role not in ("admin","operator","reader"): return None
  if write and role not in ("admin","operator"): return None
  if admin and role!="admin": return None
  return {"username":user["username"],"tenant_id":tenant_id,"role":role}
 def do_GET(self):
  path=urlparse(self.path).path
  if path in ("/","/index.html"):
   data=(WEB_ROOT/"index.html").read_bytes()
   self.send_response(200); self.send_header("Content-Type","text/html; charset=utf-8"); self.send_header("Content-Length",str(len(data))); self.end_headers(); self.wfile.write(data); return
  if path=="/health": return self.send_json({"status":"ok","service":"UNX2 Ω / LÉVIATHAN Core","mode":"local-first","external_ai_calls":False,"phase":"SPRINT_010","redis_configured":bool(os.getenv("UNX2_REDIS_URL"))})
  if not path.startswith("/api/v1/"): return self.send_json({"error":"not_found"},404)
  ctx=self.authorized()
  if not ctx: return self.send_json({"error":"authentication_or_tenant_membership_required"},401)
  tid=ctx["tenant_id"]
  if path=="/api/v1/overview":
   with connect() as db:
    counts={table:db.execute("SELECT COUNT(*) FROM "+table+" WHERE tenant_id=?",(tid,)).fetchone()[0] for table in ("approvals","events","agents","missions","memory")}
   return self.send_json({"platform":"UNX2 Ω","phase":"LEVIATHAN_CORE","tenant_id":tid,"pillars":PILLARS,"worlds":rows("SELECT * FROM worlds ORDER BY name"),"pending_approvals":rows("SELECT id FROM approvals WHERE tenant_id=? AND status='pending'",(tid,)).__len__(),"agents":counts["agents"],"missions":counts["missions"],"memory_records":counts["memory"],"recent_events":rows("SELECT * FROM events WHERE tenant_id=? ORDER BY created_at DESC LIMIT 12",(tid,))})
  if path=="/api/v1/worlds": return self.send_json({"items":rows("SELECT * FROM worlds ORDER BY name")})
  if path=="/api/v1/events": return self.send_json({"items":rows("SELECT * FROM events WHERE tenant_id=? ORDER BY created_at DESC LIMIT 100",(tid,))})
  if path=="/api/v1/bus/status": return self.send_json(neural_bus.status(connect,tenant_id=tid))
  if path=="/api/v1/bus": return self.send_json({"items":runtime_core.list_bus_events(connect,tenant_id=tid)})
  if path=="/api/v1/approvals": return self.send_json({"items":rows("SELECT * FROM approvals WHERE tenant_id=? ORDER BY created_at DESC LIMIT 100",(tid,))})
  if path=="/api/v1/memory": return self.send_json({"items":runtime_core.list_memory(connect,tenant_id=tid)})
  if path=="/api/v1/graph/entities":
   query=parse_qs(urlparse(self.path).query).get("q",[None])[0]
   return self.send_json({"items":knowledge_graph.list_entities(connect,tid,query=query)})
  if path=="/api/v1/graph/relations": return self.send_json({"items":knowledge_graph.list_relations(connect,tid)})
  if path.startswith("/api/v1/graph/neighborhood/"):
   entity_id=path.rsplit("/",1)[-1]
   item=knowledge_graph.neighborhood(connect,tid,entity_id)
   return self.send_json({"neighborhood":item} if item else {"error":"entity_not_found"},200 if item else 404)
  if path=="/api/v1/agents": return self.send_json({"items":runtime_core.list_agents(connect,tid)})
  if path=="/api/v1/missions": return self.send_json({"items":runtime_core.list_missions(connect,tid)})
  if path=="/api/v1/arbiter/runs":
   return self.send_json({"items":meta_arbiter.list_runs(connect,tid)})
  if path.startswith("/api/v1/arbiter/runs/"):
   item=meta_arbiter.get_run(connect,tid,path.rsplit("/",1)[-1])
   return self.send_json({"run":item} if item else {"error":"run_not_found"},200 if item else 404)
  if path=="/api/v1/artifacts":
   return self.send_json({"items":artifact_vault.list_artifacts(connect,tid)})
  if path.startswith("/api/v1/artifacts/verify/"):
   item=artifact_vault.verify(connect,tid,path.rsplit("/",1)[-1])
   return self.send_json({"verification":item} if item else {"error":"artifact_not_found"},200 if item else 404)
  if path.startswith("/api/v1/artifacts/"):
   item=artifact_vault.get(connect,tid,path.rsplit("/",1)[-1])
   return self.send_json({"artifact":item} if item else {"error":"artifact_not_found"},200 if item else 404)
  if path=="/api/v1/evidence/sources": return self.send_json({"items":evidence_core.list_sources(connect,tid)})
  if path=="/api/v1/evidence/claims": return self.send_json({"items":evidence_core.list_claims(connect,tid)})
  if path.startswith("/api/v1/evidence/claims/"):
   cid=path.split("/")[-1]; item=evidence_core.get_claim(connect,tid,cid)
   return self.send_json({"claim":item} if item else {"error":"claim_not_found"},200 if item else 404)
  if path=="/api/v1/ooda/cycles": return self.send_json({"items":ooda_core.list_cycles(connect,tid)})
  if path.startswith("/api/v1/ooda/cycles/"):
   item=ooda_core.get_cycle(connect,tid,path.rsplit("/",1)[-1])
   return self.send_json({"cycle":item} if item else {"error":"cycle_not_found"},200 if item else 404)
  if path=="/api/v1/identity": return self.send_json({"mode":"authenticated-local","authentication":"bearer-token","tenant_isolation":"enforced-per-membership","tenant_id":tid,"role":ctx["role"]})
  if path=="/api/v1/providers": return self.send_json({"providers":[{"id":"openai","status":"not_configured"},{"id":"anthropic","status":"not_configured"},{"id":"google","status":"not_configured"}],"external_calls_enabled":False})
  return self.send_json({"error":"not_found"},404)
 def do_POST(self):
  path=urlparse(self.path).path
  try:
   data=self.body_json()
   if path=="/api/v1/auth/login":
    user=security_core.authenticate(connect,data.get("username",""),data.get("password",""))
    if not user: return self.send_json({"error":"invalid_credentials"},401)
    return self.send_json({"access_token":security_core.issue_token(user,os.getenv("UNX2_AUTH_SECRET","")),"token_type":"Bearer","expires_in":28800,"user":user})
   if not path.startswith("/api/v1/"): return self.send_json({"error":"not_found"},404)
   admin=path.endswith("/decision")
   ctx=self.authorized(write=True,admin=admin)
   if not ctx: return self.send_json({"error":"authentication_tenant_or_role_denied"},403)
   tid=ctx["tenant_id"]
   if path=="/api/v1/events":
    message=data.get("message","")
    if not isinstance(message,str) or not message.strip(): return self.send_json({"error":"message_required"},400)
    return self.send_json({"event":log_event(data.get("kind","user"),message,tid)},201)
   if path=="/api/v1/memory":
    content=data.get("content","")
    if not isinstance(content,str) or not content.strip(): return self.send_json({"error":"content_required"},400)
    item=runtime_core.store_memory(connect,content,data.get("namespace","shared"),data.get("tags",[]),tenant_id=tid)
    log_event("memory.created",item["id"],tid); return self.send_json({"memory":item},201)
   if path=="/api/v1/graph/entities":
    entity=knowledge_graph.upsert_entity(connect,tid,data.get("entity_type"),data.get("name"),
      data.get("description",""),data.get("properties",{}),data.get("source","user"))
    log_event("graph.entity.upserted",entity["id"],tid)
    return self.send_json({"entity":entity},201)
   if path=="/api/v1/graph/relations":
    relation=knowledge_graph.add_relation(connect,tid,data.get("source_entity_id"),
      data.get("relation_type"),data.get("target_entity_id"),data.get("evidence",""),data.get("source","user"))
    log_event("graph.relation.created",relation["id"],tid)
    return self.send_json({"relation":relation},201)
   if path=="/api/v1/artifacts":
    item=artifact_vault.create(connect,tid,ctx["username"],data.get("name"),data.get("content"),
      data.get("format","text"),data.get("metadata",{}))
    log_event("artifact.created",item["id"],tid)
    return self.send_json({"artifact":item},201)
   if path=="/api/v1/evidence/sources":
    item=evidence_core.create_source(connect,tid,ctx["username"],data); log_event("evidence.source.created",item["id"],tid)
    return self.send_json({"source":item},201)
   if path=="/api/v1/evidence/claims":
    item=evidence_core.create_claim(connect,tid,ctx["username"],data.get("claim_text")); log_event("evidence.claim.created",item["id"],tid)
    return self.send_json({"claim":item},201)
   if path=="/api/v1/evidence/links":
    item=evidence_core.add_link(connect,tid,ctx["username"],data.get("claim_id"),data.get("source_id"),data.get("relation"),data.get("rationale",""),data.get("artifact_id"),data.get("graph_entity_id"))
    log_event("evidence.link.created",data.get("claim_id",""),tid); return self.send_json({"claim":item},201)
   if path.startswith("/api/v1/evidence/claims/") and path.endswith("/review"):
    if ctx["role"]!="admin": return self.send_json({"error":"admin_review_required"},403)
    cid=path.split("/")[-2]; item=evidence_core.review_claim(connect,tid,cid,ctx["username"],data.get("decision"),data.get("rationale"))
    if item is None:return self.send_json({"error":"claim_not_found"},404)
    log_event("evidence.claim.reviewed",cid+":"+item["status"],tid); return self.send_json({"claim":item})
   if path=="/api/v1/ooda/cycles":
    cycle=ooda_core.create_cycle(connect,tid,ctx["username"],data)
    approval=propose("OODA: "+cycle["decision"],"Proposed action: "+cycle["proposed_action"]+" | Cycle: "+cycle["id"],tid)
    cycle=ooda_core.attach_approval(connect,tid,cycle["id"],approval["id"])
    log_event("ooda.cycle.created",cycle["id"],tid)
    return self.send_json({"cycle":cycle,"approval":approval,"execution":"not_started"},201)
   if path=="/api/v1/arbiter/evaluate":
    run=meta_arbiter.create_run(connect,tid,ctx["username"],data.get("candidates"),data.get("mode","comparison"))
    log_event("arbiter.evaluated",run["id"],tid)
    return self.send_json({"run":run},201)
   if path=="/api/v1/agents":
    name=data.get("name","")
    if not isinstance(name,str) or not name.strip(): return self.send_json({"error":"name_required"},400)
    item=runtime_core.register_agent(connect,name,data.get("role","worker"),tenant_id=tid)
    log_event("agent.registered",item["id"],tid); return self.send_json({"agent":item},201)
   if path=="/api/v1/missions":
    title,objective=data.get("title",""),data.get("objective","")
    if not isinstance(title,str) or not title.strip() or not isinstance(objective,str) or not objective.strip(): return self.send_json({"error":"title_and_objective_required"},400)
    mission=runtime_core.create_mission(connect,title,objective,tenant_id=tid)
    approval=propose("Mission: "+title,"Review before supervised execution: "+objective,tid)
    runtime_core.attach_approval(connect,mission["id"],approval["id"],tenant_id=tid)
    return self.send_json({"mission":runtime_core.get_mission(connect,mission["id"],tid),"approval":approval,"execution":"not_started"},201)
   if path=="/api/v1/ooda/proposals":
    title,detail=data.get("title",""),data.get("detail","")
    if not isinstance(title,str) or not title.strip() or not isinstance(detail,str) or not detail.strip(): return self.send_json({"error":"title_and_detail_required"},400)
    return self.send_json({"approval":propose(title,detail,tid),"message":"Human approval required before action."},201)
   if path.startswith("/api/v1/approvals/") and path.endswith("/decision"):
    item=decide(path.split("/")[-2],data.get("decision"),tid)
    if item is None: return self.send_json({"error":"approval_not_pending_or_missing"},404)
    return self.send_json({"approval":item})
  except (ValueError,json.JSONDecodeError,TypeError):
   return self.send_json({"error":"invalid_request"},400)
  return self.send_json({"error":"not_found"},404)
 def log_message(self,fmt,*args): print("%s - %s"%(self.address_string(),fmt%args))

def run():
 init_db(); host=os.getenv("UNX2_HOST","127.0.0.1"); port=int(os.getenv("UNX2_PORT","8088"))
 print(f"UNX2 Ω Core listening on http://{host}:{port}")
 ThreadingHTTPServer((host,port),Handler).serve_forever()
if __name__=="__main__": run()

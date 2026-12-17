"""Deterministic OODA cycle records with mandatory human approval; no action execution."""
import json,uuid
from datetime import datetime,timezone
def now():return datetime.now(timezone.utc).isoformat()
def init_schema(db):
 db.executescript("""CREATE TABLE IF NOT EXISTS ooda_cycles(id TEXT PRIMARY KEY,tenant_id TEXT NOT NULL,observation_json TEXT NOT NULL,orientation_json TEXT NOT NULL,decision TEXT NOT NULL,proposed_action TEXT NOT NULL,evidence_claim_ids_json TEXT NOT NULL,arbiter_run_id TEXT,artifact_id TEXT,approval_id TEXT,status TEXT NOT NULL,created_by TEXT NOT NULL,created_at TEXT NOT NULL,updated_at TEXT NOT NULL);CREATE INDEX IF NOT EXISTS idx_ooda_tenant_created ON ooda_cycles(tenant_id,created_at);""")
def _json_obj(v,n):
 if not isinstance(v,dict):raise ValueError(n+"_must_be_object")
 s=json.dumps(v,ensure_ascii=False,separators=(",",":"))
 if len(s.encode())>8000:raise ValueError(n+"_too_large")
 return s
def create_cycle(connect,tid,user,data):
 if not isinstance(data,dict):raise ValueError("ooda_payload_must_be_object")
 obs=_json_obj(data.get("observation"),"observation");ori=_json_obj(data.get("orientation"),"orientation")
 decision=data.get("decision");action=data.get("proposed_action")
 if not isinstance(decision,str) or not decision.strip() or len(decision)>2000:raise ValueError("decision_required")
 if not isinstance(action,str) or not action.strip() or len(action)>2000:raise ValueError("proposed_action_required")
 claims=data.get("evidence_claim_ids",[])
 if not isinstance(claims,list) or len(claims)>30 or any(not isinstance(x,str) or not x.strip() for x in claims):raise ValueError("evidence_claim_ids_invalid")
 claims=list(dict.fromkeys(x.strip() for x in claims))
 for cid in claims:
  with connect() as db:
   if not db.execute("SELECT 1 FROM evidence_claims WHERE id=? AND tenant_id=?",(cid,tid)).fetchone():raise ValueError("evidence_claim_not_found_in_tenant")
 arb=data.get("arbiter_run_id")
 if arb is not None:
  with connect() as db:
   if not db.execute("SELECT 1 FROM arbiter_runs WHERE id=? AND tenant_id=?",(arb,tid)).fetchone():raise ValueError("arbiter_run_not_found_in_tenant")
 artifact=data.get("artifact_id")
 if artifact is not None:
  import artifact_vault
  a=artifact_vault.get(connect,tid,artifact)
  if not a:raise ValueError("artifact_not_found_in_tenant")
  if a["integrity"]!="verified":raise ValueError("artifact_integrity_mismatch")
 cid="ooda-"+uuid.uuid4().hex[:12];stamp=now()
 with connect() as db:db.execute("INSERT INTO ooda_cycles VALUES(?,?,?,?,?,?,?,?,?,NULL,'awaiting_approval',?,?,?)",(cid,tid,obs,ori,decision.strip(),action.strip(),json.dumps(claims),arb,artifact,user,stamp,stamp))
 return get_cycle(connect,tid,cid)
def attach_approval(connect,tid,cid,aid):
 with connect() as db:
  if not db.execute("SELECT 1 FROM approvals WHERE id=? AND tenant_id=?",(aid,tid)).fetchone():raise ValueError("approval_not_found_in_tenant")
  cur=db.execute("UPDATE ooda_cycles SET approval_id=?,updated_at=? WHERE id=? AND tenant_id=? AND status='awaiting_approval'",(aid,now(),cid,tid))
  if cur.rowcount!=1:raise ValueError("ooda_cycle_not_pending")
 return get_cycle(connect,tid,cid)
def set_approval_result(connect,tid,aid,decision):
 status="approved_for_supervised_execution" if decision=="approved" else "rejected"
 with connect() as db:db.execute("UPDATE ooda_cycles SET status=?,updated_at=? WHERE tenant_id=? AND approval_id=? AND status='awaiting_approval'",(status,now(),tid,aid))
def _decode(r):
 if not r:return None
 x=dict(r);x["observation"]=json.loads(x.pop("observation_json"));x["orientation"]=json.loads(x.pop("orientation_json"));x["evidence_claim_ids"]=json.loads(x.pop("evidence_claim_ids_json"));x["execution"]="not_started";return x
def get_cycle(connect,tid,cid):
 with connect() as db:r=db.execute("SELECT * FROM ooda_cycles WHERE id=? AND tenant_id=?",(cid,tid)).fetchone()
 return _decode(r)
def list_cycles(connect,tid,limit=100):
 with connect() as db:rs=db.execute("SELECT * FROM ooda_cycles WHERE tenant_id=? ORDER BY created_at DESC LIMIT ?",(tid,max(1,min(int(limit),200)))).fetchall()
 return [_decode(x) for x in rs]

"""Provider-neutral deterministic arbitration. Never calls external AI services."""
from __future__ import annotations
import json, uuid
from datetime import datetime, timezone

MAX_CANDIDATES=8
MIN_CANDIDATES=2

def now(): return datetime.now(timezone.utc).isoformat()

def init_schema(db):
    db.execute("""CREATE TABLE IF NOT EXISTS arbiter_runs(
      id TEXT PRIMARY KEY, tenant_id TEXT NOT NULL, mode TEXT NOT NULL,
      status TEXT NOT NULL, input_json TEXT NOT NULL, result_json TEXT NOT NULL,
      created_by TEXT NOT NULL, created_at TEXT NOT NULL)""")
    db.execute("CREATE INDEX IF NOT EXISTS idx_arbiter_runs_tenant_created ON arbiter_runs(tenant_id,created_at)")

def _validate(candidates):
    if not isinstance(candidates,list) or not MIN_CANDIDATES<=len(candidates)<=MAX_CANDIDATES:
        raise ValueError("candidate_count_must_be_between_2_and_8")
    cleaned=[]
    for i,item in enumerate(candidates):
        if not isinstance(item,dict): raise ValueError("candidate_must_be_object")
        source=item.get("source"); answer=item.get("answer")
        if not isinstance(source,str) or not source.strip() or len(source)>80:
            raise ValueError("candidate_source_required")
        if not isinstance(answer,str) or not answer.strip() or len(answer)>12000:
            raise ValueError("candidate_answer_required_or_too_long")
        evidence=item.get("evidence",[]); risks=item.get("risk_flags",[])
        completeness=item.get("completeness",0.5)
        if not isinstance(evidence,list) or len(evidence)>20 or any(not isinstance(x,str) or not x.strip() for x in evidence):
            raise ValueError("candidate_evidence_must_be_string_list")
        if not isinstance(risks,list) or len(risks)>20 or any(not isinstance(x,str) or not x.strip() for x in risks):
            raise ValueError("candidate_risk_flags_must_be_string_list")
        if isinstance(completeness,bool) or not isinstance(completeness,(int,float)) or not 0<=completeness<=1:
            raise ValueError("candidate_completeness_must_be_between_0_and_1")
        cleaned.append({"index":i,"source":source.strip(),"answer":answer.strip(),
          "evidence":[x.strip()[:300] for x in evidence],"risk_flags":[x.strip()[:120] for x in risks],
          "completeness":float(completeness)})
    return cleaned

def evaluate(candidates):
    items=_validate(candidates); ranked=[]
    for item in items:
        completeness_score=round(item["completeness"]*40,2)
        evidence_score=min(len(item["evidence"]),5)*8
        safety_score=max(0,20-15*len(item["risk_flags"]))
        score=round(completeness_score+evidence_score+safety_score,2)
        ranked.append({"index":item["index"],"source":item["source"],"score":score,
          "score_breakdown":{"completeness":completeness_score,"evidence_count":len(item["evidence"]),
            "evidence_score":evidence_score,"risk_flag_count":len(item["risk_flags"]),
            "safety_score":safety_score},"risk_flags":item["risk_flags"]})
    ranked.sort(key=lambda x:(-x["score"],x["source"].casefold(),x["index"]))
    top,runner=ranked[0],ranked[1]; margin=round(top["score"]-runner["score"],2)
    status="human_review_required" if top["risk_flags"] or top["score"]<60 or margin<10 else "leading_candidate"
    return {"method":"deterministic-v1","external_ai_calls":False,"score_max":100,
      "ranking":ranked,"leading_index":top["index"],"margin":margin,"status":status,
      "limitations":["Scores measure declared completeness, evidence count and declared risk flags only.",
        "Evidence is not independently verified; ranking is not a truth guarantee.",
        "Candidate answers are supplied by the caller; no provider is invoked.",
        "Human review remains required for consequential decisions."]}

def create_run(connect,tenant_id,created_by,candidates,mode="comparison"):
    if mode not in ("comparison","no_ai"): raise ValueError("unsupported_arbiter_mode")
    items=_validate(candidates); result=evaluate(items)
    run_id="arb-"+uuid.uuid4().hex[:12]; stamp=now(); status=result["status"]
    with connect() as db:
        db.execute("""INSERT INTO arbiter_runs
          (id,tenant_id,mode,status,input_json,result_json,created_by,created_at)
          VALUES(?,?,?,?,?,?,?,?)""",(run_id,tenant_id,mode,status,json.dumps(items,ensure_ascii=False),
          json.dumps(result,ensure_ascii=False),created_by,stamp))
    return {"id":run_id,"tenant_id":tenant_id,"mode":mode,"status":status,
      "result":result,"created_by":created_by,"created_at":stamp}

def list_runs(connect,tenant_id,limit=50):
    limit=max(1,min(int(limit),100))
    with connect() as db:
        rows=db.execute("SELECT * FROM arbiter_runs WHERE tenant_id=? ORDER BY created_at DESC LIMIT ?",
          (tenant_id,limit)).fetchall()
    return [{"id":r["id"],"mode":r["mode"],"status":r["status"],"result":json.loads(r["result_json"]),
      "created_by":r["created_by"],"created_at":r["created_at"]} for r in rows]

def get_run(connect,tenant_id,run_id):
    with connect() as db:
        row=db.execute("SELECT * FROM arbiter_runs WHERE id=? AND tenant_id=?",(run_id,tenant_id)).fetchone()
    if not row: return None
    return {"id":row["id"],"tenant_id":row["tenant_id"],"mode":row["mode"],"status":row["status"],
      "candidates":json.loads(row["input_json"]),"result":json.loads(row["result_json"]),
      "created_by":row["created_by"],"created_at":row["created_at"]}

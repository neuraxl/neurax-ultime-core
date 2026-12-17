"""UNX2 Ω Foundation — local-first control plane, no external AI calls."""
from __future__ import annotations
import json, os, sqlite3, uuid
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlparse\nimport runtime_core

ROOT = Path(__file__).resolve().parents[1]
DB_PATH = Path(os.getenv("UNX2_DB_PATH", ROOT / "data" / "unx2.db"))
WEB_ROOT = ROOT / "frontend"
PILLARS = [
    {"id":"phd","name":"PHd","purpose":"Recherche, preuves et validation scientifique","mode":"research"},
    {"id":"no-ai","name":"NO AI","purpose":"Calculs et règles déterministes sans modèle IA","mode":"deterministic"},
    {"id":"red-team","name":"RED TEAM","purpose":"Tests défensifs autorisés et exercices contrôlés","mode":"authorized-security"},
    {"id":"artifact","name":"ARTIFACT","purpose":"Production et versionnement des livrables","mode":"production"},
    {"id":"ooda","name":"OODA","purpose":"Observer, orienter, décider, agir sous supervision","mode":"supervised-control"},
]
WORLDS = [
    ("health","UNX2 HEALTH","Santé et services","planned"),
    ("finance","UNX2 FINANCE","Économie et comptabilité","planned"),
    ("creative","UNX2 CREATIVE","Art, musique et vidéo","planned"),
    ("academy","UNX2 ACADEMY","Éducation et recherche","planned"),
    ("security","UNX2 SECURITY","Horus, Sentinel et défense","planned"),
    ("world","UNX2 WORLD","Territoires, habitat et simulations","planned"),
    ("leviathan","LÉVIATHAN CORE","Orchestration et gouvernance","foundation"),
]

def now():
    return datetime.now(timezone.utc).isoformat()

def connect():
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    db = sqlite3.connect(DB_PATH)
    db.row_factory = sqlite3.Row
    return db

def init_db():
    with connect() as db:
        db.executescript("""
        CREATE TABLE IF NOT EXISTS worlds(id TEXT PRIMARY KEY,name TEXT NOT NULL,description TEXT NOT NULL,status TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS events(id TEXT PRIMARY KEY,kind TEXT NOT NULL,message TEXT NOT NULL,created_at TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS approvals(id TEXT PRIMARY KEY,title TEXT NOT NULL,detail TEXT NOT NULL,status TEXT NOT NULL,created_at TEXT NOT NULL,decided_at TEXT);
        """)
        runtime_core.init_schema(db)\n        for world in WORLDS:
            db.execute("INSERT OR IGNORE INTO worlds VALUES(?,?,?,?)", world)
        db.execute("INSERT OR IGNORE INTO events VALUES(?,?,?,?)",
                   ("evt-foundation","system","UNX2 Ω Foundation initialized",now()))

def rows(sql, params=()):
    with connect() as db:
        return [dict(r) for r in db.execute(sql, params).fetchall()]

def log_event(kind, message):
    event_id = "evt-" + uuid.uuid4().hex[:12]
    with connect() as db:
        db.execute("INSERT INTO events VALUES(?,?,?,?)", (event_id, kind, message[:500], now()))
    return {"id":event_id,"kind":kind,"message":message,"created_at":now()}

def propose(title, detail):
    approval_id = "apr-" + uuid.uuid4().hex[:12]
    with connect() as db:
        db.execute("INSERT INTO approvals VALUES(?,?,?,?,?,NULL)",
                   (approval_id, title[:160], detail[:1000], "pending", now()))
    log_event("ooda.proposal", f"Approval required: {title}")
    return rows("SELECT * FROM approvals WHERE id=?", (approval_id,))[0]

def decide(approval_id, decision):
    if decision not in ("approved","rejected"):
        raise ValueError("Decision must be approved or rejected")
    with connect() as db:
        cur = db.execute("UPDATE approvals SET status=?, decided_at=? WHERE id=? AND status='pending'",
                         (decision, now(), approval_id))
        if cur.rowcount != 1:
            return None
    with connect() as db:
        db.execute("UPDATE missions SET status=? WHERE approval_id=? AND status='awaiting_approval'",
                   ("approved_for_supervised_execution" if decision == "approved" else "rejected", approval_id))
    log_event("approval." + decision, f"{approval_id} {decision}")
    return rows("SELECT * FROM approvals WHERE id=?", (approval_id,))[0]

class Handler(BaseHTTPRequestHandler):
    server_version = "UNX2-Foundation/0.1"

    def send_json(self, payload, status=200):
        body = json.dumps(payload, ensure_ascii=False).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def body_json(self):
        length = min(int(self.headers.get("Content-Length", "0")), 10000)
        return json.loads(self.rfile.read(length) or b"{}")

    def do_GET(self):
        path = urlparse(self.path).path
        if path in ("/", "/index.html"):
            data = (WEB_ROOT / "index.html").read_bytes()
            self.send_response(200); self.send_header("Content-Type","text/html; charset=utf-8")
            self.send_header("Content-Length",str(len(data))); self.end_headers(); self.wfile.write(data); return
        if path == "/health":
            return self.send_json({"status":"ok","service":"UNX2 Ω Foundation","mode":"local-first","external_ai_calls":False})
        if path == "/api/v1/overview":
            return self.send_json({"platform":"UNX2 Ω","phase":"FOUNDATION","pillars":PILLARS,
                "worlds":rows("SELECT * FROM worlds ORDER BY name"),
                "pending_approvals":len(rows("SELECT id FROM approvals WHERE status='pending'")),
                "recent_events":rows("SELECT * FROM events ORDER BY created_at DESC LIMIT 12")})
        if path == "/api/v1/worlds":
            return self.send_json({"items":rows("SELECT * FROM worlds ORDER BY name")})
        if path == "/api/v1/events":
            return self.send_json({"items":rows("SELECT * FROM events ORDER BY created_at DESC LIMIT 100")})
        if path == "/api/v1/approvals":
            return self.send_json({"items":rows("SELECT * FROM approvals ORDER BY created_at DESC LIMIT 100")})
        return self.send_json({"error":"not_found"},404)

    def do_POST(self):
        path = urlparse(self.path).path
        try:
            data = self.body_json()
            if path == "/api/v1/ooda/proposals":
                title, detail = data.get("title","").strip(), data.get("detail","").strip()
                if not title or not detail: return self.send_json({"error":"title_and_detail_required"},400)
                item = propose(title, detail)
                return self.send_json({"approval":item,"message":"Human approval required before action."},201)
            if path.startswith("/api/v1/approvals/") and path.endswith("/decision"):
                approval_id = path.split("/")[-2]
                decision = data.get("decision")
                if decision not in ("approved","rejected"): return self.send_json({"error":"invalid_decision"},400)
                item = decide(approval_id, decision)
                if item is None: return self.send_json({"error":"approval_not_pending_or_missing"},409)
                return self.send_json({"approval":item})
            if path == "/api/v1/events":
                kind, message = data.get("kind","user"), data.get("message","")
                if not isinstance(message,str) or not message.strip(): return self.send_json({"error":"message_required"},400)
                return self.send_json({"event":log_event(str(kind),message)},201)
        except (ValueError, json.JSONDecodeError):
            return self.send_json({"error":"invalid_request"},400)
        return self.send_json({"error":"not_found"},404)

    def log_message(self, fmt, *args):
        print("%s - %s" % (self.address_string(), fmt % args))

def run():
    init_db()
    host = os.getenv("UNX2_HOST","127.0.0.1")
    port = int(os.getenv("UNX2_PORT","8088"))
    print(f"UNX2 Ω Foundation listening on http://{host}:{port}")
    ThreadingHTTPServer((host,port), Handler).serve_forever()

if __name__ == "__main__":
    run()

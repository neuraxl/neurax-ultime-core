import os, tempfile, unittest
from datetime import datetime, timezone, timedelta
from pathlib import Path
import main, neural_bus, runtime_core, security_core, websocket_gateway

class FakeRedis:
    def __init__(self): self.items=[]
    def xadd(self,key,fields,maxlen=None,approximate=None):
        self.items.append((key,fields))
        return "1-0"

class BrokenRedis:
    def xadd(self,*args,**kwargs): raise TimeoutError("redis timeout")

class NeuralBusTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        main.DB_PATH=Path(self.tmp.name)/"bus.db"
        main.init_db()
    def tearDown(self): self.tmp.cleanup()
    def test_event_is_persisted_to_tenant_outbox(self):
        event=runtime_core.publish(main.connect,"test.event",{"ok":True},tenant_id="tenant-a")
        with main.connect() as db:
            row=db.execute("SELECT * FROM bus_outbox WHERE tenant_id=?",("tenant-a",)).fetchone()
        self.assertIsNotNone(row)
        self.assertIn("tenant-a",row["stream_key"])
        self.assertEqual(event["tenant_id"],"tenant-a")
    def test_dispatch_uses_tenant_stream_and_marks_delivered(self):
        runtime_core.publish(main.connect,"test.event",{"ok":True},tenant_id="tenant-b")
        client=FakeRedis()
        result=neural_bus.dispatch_pending(main.connect,client=client)
        self.assertEqual(result["delivered"],1)
        self.assertIn("unx2:tenant:tenant-b:events",client.items[0][0])
        with main.connect() as db:
            status=db.execute("SELECT status FROM bus_outbox WHERE tenant_id='tenant-b'").fetchone()["status"]
        self.assertEqual(status,"delivered")
    def test_no_redis_keeps_durable_local_outbox(self):
        runtime_core.publish(main.connect,"local.event",{"mode":"offline"},tenant_id="tenant-c")
        result=neural_bus.dispatch_pending(main.connect,redis_url=None,client=None)
        self.assertEqual(result["status"],"local_only")
        self.assertGreaterEqual(result["pending"],1)
    def test_failed_delivery_schedules_backoff(self):
        runtime_core.publish(main.connect,"retry.event",{},tenant_id="tenant-d")
        result=neural_bus.dispatch_pending(main.connect,client=BrokenRedis())
        self.assertEqual(result["pending"],1)
        with main.connect() as db:
            row=db.execute("SELECT attempts,next_attempt_at,status FROM bus_outbox WHERE tenant_id='tenant-d'").fetchone()
        self.assertEqual(row["attempts"],1)
        self.assertEqual(row["status"],"pending")
        self.assertIsNotNone(row["next_attempt_at"])
        self.assertEqual(neural_bus.dispatch_pending(main.connect,client=FakeRedis())["delivered"],0)
    def test_repeated_failures_move_message_to_dead_letter(self):
        runtime_core.publish(main.connect,"dead.event",{},tenant_id="tenant-e")
        with main.connect() as db:
            row=db.execute("SELECT id FROM bus_outbox WHERE tenant_id='tenant-e'").fetchone()
            db.execute("UPDATE bus_outbox SET attempts=11,next_attempt_at=? WHERE id=?",
                       ((datetime.now(timezone.utc)-timedelta(seconds=1)).isoformat(),row["id"]))
        result=neural_bus.dispatch_pending(main.connect,client=BrokenRedis())
        self.assertEqual(result["dead_letter"],1)
        with main.connect() as db:
            state=db.execute("SELECT status,dead_letter_at FROM bus_outbox WHERE id=?",(row["id"],)).fetchone()
        self.assertEqual(state["status"],"dead_letter")
        self.assertIsNotNone(state["dead_letter_at"])

class WebSocketTenantAuthTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        main.DB_PATH=Path(self.tmp.name)/"ws.db"
        websocket_gateway.DB_PATH=main.DB_PATH
        main.init_db()
        self.secret="z"*40
        os.environ["UNX2_AUTH_SECRET"]=self.secret
        with main.connect() as db:
            db.execute("INSERT INTO organizations(id,name) VALUES(?,?)",("tenant-ws","WS Tenant"))
            db.execute("INSERT INTO auth_users(username,password_hash,role) VALUES(?,?,?)",
                       ("ws-user",security_core.hash_password("Long-Unique-Password-42"),"admin"))
            db.execute("INSERT INTO tenant_memberships(username,tenant_id,role) VALUES(?,?,?)",
                       ("ws-user","tenant-default","admin"))
    def tearDown(self):
        os.environ.pop("UNX2_AUTH_SECRET",None)
        self.tmp.cleanup()
    def test_websocket_accepts_only_member_tenant(self):
        token=security_core.issue_token({"username":"ws-user","role":"admin"},self.secret)
        identity=websocket_gateway.tenant_for_token(token,"tenant-default",self.secret)
        self.assertEqual(identity["tenant_id"],"tenant-default")
        self.assertIsNone(websocket_gateway.tenant_for_token(token,"tenant-ws",self.secret))
    def test_websocket_rejects_invalid_token(self):
        self.assertIsNone(websocket_gateway.tenant_for_token("bad-token","tenant-default",self.secret))

if __name__=="__main__": unittest.main()

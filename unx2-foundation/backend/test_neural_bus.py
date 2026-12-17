import tempfile, unittest
from pathlib import Path
import main, neural_bus, runtime_core

class FakeRedis:
    def __init__(self): self.items=[]
    def xadd(self,key,fields,maxlen=None,approximate=None):
        self.items.append((key,fields))
        return "1-0"

class NeuralBusTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        main.DB_PATH=Path(self.tmp.name)/"bus.db"
        main.init_db()
    def tearDown(self): self.tmp.cleanup()
    def test_event_is_persisted_to_tenant_outbox(self):
        event=runtime_core.publish(main.connect,"test.event",{"ok":True},tenant_id="tenant-a")
        with main.connect() as db:
            row=db.execute("SELECT * FROM bus_outbox WHERE tenant_id=?",( "tenant-a",)).fetchone()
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

if __name__=="__main__": unittest.main()

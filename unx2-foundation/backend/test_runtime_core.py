import tempfile, unittest
from pathlib import Path
import main, runtime_core

class RuntimeCoreTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        main.DB_PATH=Path(self.tmp.name)/"runtime.db"
        main.init_db()
    def tearDown(self): self.tmp.cleanup()
    def test_memory_round_trip(self):
        item=runtime_core.store_memory(main.connect,"UNX2 shared context",tags=["test"])
        self.assertEqual(runtime_core.list_memory(main.connect)[0]["id"],item["id"])
    def test_agent_registration(self):
        item=runtime_core.register_agent(main.connect,"NEXUS","coordinator")
        self.assertEqual(runtime_core.list_agents(main.connect)[0]["role"],"coordinator")
    def test_mission_starts_awaiting_approval(self):
        item=runtime_core.create_mission(main.connect,"Build connector","Connect world service")
        self.assertEqual(item["status"],"awaiting_approval")
    def test_event_bus_persists_event(self):
        item=runtime_core.publish(main.connect,"world.created",{"world":"health"},"test")
        found=runtime_core.list_bus_events(main.connect)
        self.assertEqual(found[0]["id"],item["id"])
        self.assertEqual(found[0]["payload"]["world"],"health")

if __name__=="__main__": unittest.main()

import tempfile, unittest
from pathlib import Path
import main, knowledge_graph

class KnowledgeGraphTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        main.DB_PATH=Path(self.tmp.name)/"graph.db"
        main.init_db()
    def tearDown(self): self.tmp.cleanup()

    def test_entity_upsert_is_deterministic_and_normalized(self):
        first=knowledge_graph.upsert_entity(main.connect,"tenant-a","Project","NeuraX")
        second=knowledge_graph.upsert_entity(main.connect,"tenant-a","project","  NEURAX  ",
                                             description="Updated description")
        self.assertEqual(first["id"],second["id"])
        self.assertEqual(second["description"],"Updated description")
        self.assertEqual(len(knowledge_graph.list_entities(main.connect,"tenant-a")),1)

    def test_relation_and_neighborhood(self):
        a=knowledge_graph.upsert_entity(main.connect,"tenant-a","project","LÉVIATHAN")
        b=knowledge_graph.upsert_entity(main.connect,"tenant-a","component","UNX2")
        rel=knowledge_graph.add_relation(main.connect,"tenant-a",a["id"],"contains",b["id"],
                                         evidence="Architecture record",source="design-note")
        graph=knowledge_graph.neighborhood(main.connect,"tenant-a",a["id"])
        self.assertEqual(graph["entity"]["id"],a["id"])
        self.assertEqual(len(graph["entities"]),2)
        self.assertEqual(graph["relations"][0]["id"],rel["id"])

    def test_cross_tenant_relation_is_rejected(self):
        a=knowledge_graph.upsert_entity(main.connect,"tenant-a","project","Private A")
        b=knowledge_graph.upsert_entity(main.connect,"tenant-b","project","Private B")
        with self.assertRaisesRegex(ValueError,"entity_not_found_in_tenant"):
            knowledge_graph.add_relation(main.connect,"tenant-a",a["id"],"knows",b["id"])

    def test_search_is_tenant_scoped(self):
        knowledge_graph.upsert_entity(main.connect,"tenant-a","project","NeuraX")
        knowledge_graph.upsert_entity(main.connect,"tenant-b","project","NeuraX Secret")
        self.assertEqual(len(knowledge_graph.list_entities(main.connect,"tenant-a",query="NeuraX")),1)
        self.assertEqual(len(knowledge_graph.list_entities(main.connect,"tenant-a",query="Secret")),0)

    def test_invalid_properties_and_self_relation_rejected(self):
        with self.assertRaisesRegex(ValueError,"properties_must_be_object"):
            knowledge_graph.upsert_entity(main.connect,"tenant-a","thing","A",properties=[])
        a=knowledge_graph.upsert_entity(main.connect,"tenant-a","thing","A")
        with self.assertRaisesRegex(ValueError,"self_relation_not_allowed"):
            knowledge_graph.add_relation(main.connect,"tenant-a",a["id"],"loops",a["id"])

if __name__=="__main__": unittest.main()

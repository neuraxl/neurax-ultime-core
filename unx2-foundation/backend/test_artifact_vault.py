import tempfile, unittest
from pathlib import Path
import main, artifact_vault

class ArtifactVaultTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        main.DB_PATH=Path(self.tmp.name)/"artifacts.db"
        main.init_db()
    def tearDown(self): self.tmp.cleanup()
    def test_versioning_is_append_only(self):
        a=artifact_vault.create(main.connect,"tenant-a","alice","architecture.md","# V1","markdown")
        b=artifact_vault.create(main.connect,"tenant-a","alice","architecture.md","# V2","markdown")
        self.assertEqual((a["version"],b["version"]),(1,2))
        self.assertEqual(artifact_vault.get(main.connect,"tenant-a",a["id"])["content"],"# V1")
    def test_sha256_integrity(self):
        item=artifact_vault.create(main.connect,"tenant-a","alice","note.txt","hello")
        self.assertEqual(item["sha256"],"2cf24dba5fb0a30e26e83b2ac5b9e29e1b161e5c1fa7425e73043362938b9824")
        self.assertEqual(artifact_vault.verify(main.connect,"tenant-a",item["id"])["integrity"],"verified")
    def test_tenant_isolation(self):
        item=artifact_vault.create(main.connect,"tenant-a","alice","private","secret")
        self.assertIsNone(artifact_vault.get(main.connect,"tenant-b",item["id"]))
        self.assertEqual(artifact_vault.list_artifacts(main.connect,"tenant-b"),[])
    def test_json_format_validation(self):
        with self.assertRaisesRegex(ValueError,"artifact_json_invalid"):
            artifact_vault.create(main.connect,"tenant-a","alice","bad.json","{bad","json")
        item=artifact_vault.create(main.connect,"tenant-a","alice","good.json",'{"ok":true}',"json")
        self.assertEqual(artifact_vault.get(main.connect,"tenant-a",item["id"])["integrity"],"verified")
    def test_limits_and_formats(self):
        with self.assertRaisesRegex(ValueError,"artifact_content_too_large"):
            artifact_vault.create(main.connect,"tenant-a","alice","big","x"*(artifact_vault.MAX_CONTENT_BYTES+1))
        with self.assertRaisesRegex(ValueError,"unsupported_artifact_format"):
            artifact_vault.create(main.connect,"tenant-a","alice","binary","abc","exe")
if __name__=="__main__": unittest.main()

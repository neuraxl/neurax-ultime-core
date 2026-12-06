from pathlib import Path
import unittest


REPOSITORY_ROOT = Path(__file__).resolve().parents[2]
AVATAR_PAGE = REPOSITORY_ROOT / "muse-omega" / "avatar.html"
README = REPOSITORY_ROOT / "muse-omega" / "README.md"


class AvatarAssetImportTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.html = AVATAR_PAGE.read_text(encoding="utf-8")
        cls.readme = README.read_text(encoding="utf-8")

    def test_local_glb_and_vrm_formats_are_exposed(self):
        self.assertIn('accept=".glb,.vrm', self.html)
        self.assertIn("['glb','vrm']", self.html)

    def test_upload_size_is_bounded_to_50_mib(self):
        self.assertIn("50*1024*1024", self.html)

    def test_models_are_parsed_in_browser_with_gltf_loader(self):
        self.assertIn("new GLTFLoader()", self.html)
        self.assertIn("gltfLoader.parse(buffer", self.html)
        self.assertIn("type=\"importmap\"", self.html)

    def test_procedural_fallback_can_be_restored(self):
        self.assertIn("function showProcedural()", self.html)
        self.assertIn("useProcedural", self.html)
        self.assertIn("body.visible=true", self.html)

    def test_documentation_states_local_only_behavior(self):
        self.assertIn("not sent to the API", self.readme)
        self.assertIn("self-contained", self.readme)


if __name__ == "__main__":
    unittest.main()

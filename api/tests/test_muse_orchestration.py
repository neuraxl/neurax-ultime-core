import unittest

from api.app.muse_orchestration import create_mission_record, load_model_pool, mission_summary


class ArbiterConfigurationTests(unittest.TestCase):
    def test_empty_pool_is_supported(self):
        self.assertEqual(load_model_pool(""), [])

    def test_only_supported_provider_endpoints_are_loaded(self):
        pool = load_model_pool(
            '[{"id":"local","provider":"ollama","base_url":"http://localhost:11434","model":"llama3"},'
            '{"id":"ignored","provider":"unsupported","base_url":"https://example.test","model":"x"}]'
        )
        self.assertEqual(len(pool), 1)
        self.assertEqual(pool[0]["id"], "local")

    def test_malformed_configuration_is_rejected(self):
        with self.assertRaises(ValueError):
            load_model_pool("{not-json}")


class SupervisedMissionTests(unittest.TestCase):
    def test_external_effects_wait_for_human_approval(self):
        mission = create_mission_record("Publier un communiqué", [
            {"kind": "publish", "description": "Publier sur le compte officiel"}
        ])
        self.assertEqual(mission["steps"][0]["status"], "awaiting_approval")

    def test_unknown_step_kind_falls_back_to_safe_analysis(self):
        mission = create_mission_record("Examiner un sujet", [
            {"kind": "execute_shell", "description": "Commande inconnue"}
        ])
        self.assertEqual(mission["steps"][0]["kind"], "analyze")
        self.assertEqual(mission["steps"][0]["status"], "queued")

    def test_summary_counts_progress(self):
        mission = create_mission_record("Analyser", [
            {"kind": "analyze", "description": "Étude"},
            {"kind": "delete", "description": "Effacement"},
        ])
        summary = mission_summary(mission)
        self.assertEqual(summary["progress"]["total"], 2)
        self.assertEqual(summary["progress"]["queued"], 1)
        self.assertEqual(summary["progress"]["awaiting_approval"], 1)


if __name__ == "__main__":
    unittest.main()

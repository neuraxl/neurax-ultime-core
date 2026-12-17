import unittest

from api.app.pil import ALL_PROFILES, prepare_pil_envelope, select_profiles


class PILProfileTests(unittest.TestCase):
    def test_all_mode_enables_all_five_profiles(self):
        selected, _ = select_profiles("anything", mode="all")
        self.assertEqual(selected, list(ALL_PROFILES))
        self.assertEqual(len(selected), 5)

    def test_build_task_activates_build_review_stack(self):
        selected, _ = select_profiles("Build and implement a secure API prototype")
        self.assertIn("phd", selected)
        self.assertIn("artifact", selected)
        self.assertIn("red_team", selected)

    def test_custom_rejects_unknown_profile(self):
        with self.assertRaises(ValueError):
            select_profiles("task", mode="custom", requested=["superpower"])

    def test_envelope_contains_governance_constraints(self):
        envelope = prepare_pil_envelope("Create and launch a workflow", mode="all")
        self.assertEqual(len(envelope["system_instructions"]), 5)
        self.assertTrue(envelope["constraints"]["human_approval_for_external_or_irreversible_actions"])
        self.assertEqual(envelope["runtime_status"], "prompt_envelope_ready_provider_not_connected_by_this_module")


if __name__ == "__main__":
    unittest.main()

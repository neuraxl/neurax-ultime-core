import unittest

from api.app.meta_arbiter import MetaArbiter, ProviderCandidate, ProviderUnavailable


class FakeProvider:
    name = "test-provider"

    async def generate(self, *, task, system_instructions):
        return ProviderCandidate(
            provider=self.name,
            model="fake-model",
            content=f"processed: {task}",
        )


class MetaArbiterTests(unittest.IsolatedAsyncioTestCase):
    async def test_empty_registry_fails_closed(self):
        arbiter = MetaArbiter()
        self.assertFalse(arbiter.status["ready"])
        with self.assertRaises(ProviderUnavailable):
            await arbiter.generate_candidates(task="hello", system_instructions=[])

    async def test_registered_provider_returns_candidate(self):
        arbiter = MetaArbiter([FakeProvider()])
        candidates = await arbiter.generate_candidates(
            task="hello",
            system_instructions=["Be precise"],
        )
        result = arbiter.synthesize(candidates)
        self.assertEqual(result["candidate_count"], 1)
        self.assertEqual(result["candidates"][0]["provider"], "test-provider")
        self.assertIn("processed: hello", result["candidates"][0]["content"])


if __name__ == "__main__":
    unittest.main()

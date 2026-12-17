"""Provider-neutral META-ARBITER contract for NeuraX PIL Omega.

Concrete provider adapters (OpenAI, Anthropic, Google, etc.) are intentionally
registered by the host application after credentials and policy are configured.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Protocol, Sequence


class ProviderUnavailable(RuntimeError):
    """Raised when no permitted model provider is ready."""


@dataclass(frozen=True)
class ProviderCandidate:
    provider: str
    model: str
    content: str


class ModelProvider(Protocol):
    name: str

    async def generate(self, *, task: str, system_instructions: Sequence[str]) -> ProviderCandidate:
        """Generate one candidate using the normalized PIL instruction envelope."""


class MetaArbiter:
    """Dispatch to configured providers and return auditable candidates."""

    def __init__(self, providers: Sequence[ModelProvider] = ()) -> None:
        self._providers = tuple(providers)

    @property
    def status(self) -> dict:
        return {
            "configured_provider_count": len(self._providers),
            "providers": [provider.name for provider in self._providers],
            "ready": bool(self._providers),
        }

    async def generate_candidates(self, *, task: str, system_instructions: Sequence[str]) -> list[ProviderCandidate]:
        if not self._providers:
            raise ProviderUnavailable(
                "No model provider is configured. Register an authenticated provider adapter before execution."
            )
        # Sequential dispatch gives predictable cost and failure behavior.
        candidates: list[ProviderCandidate] = []
        failures: list[str] = []
        for provider in self._providers:
            try:
                candidates.append(
                    await provider.generate(task=task, system_instructions=system_instructions)
                )
            except Exception as exc:  # isolate provider failure; never expose secrets
                failures.append(provider.name)
        if not candidates:
            raise ProviderUnavailable(
                "All configured providers failed: " + ", ".join(failures)
            )
        return candidates

    @staticmethod
    def synthesize(candidates: Sequence[ProviderCandidate]) -> dict:
        """Return inspectable candidates; synthesis remains a separate arbiter policy."""
        return {
            "candidate_count": len(candidates),
            "candidates": [
                {"provider": item.provider, "model": item.model, "content": item.content}
                for item in candidates
            ],
            "synthesis_status": "candidates_returned_no_cross_model_synthesis_yet",
        }

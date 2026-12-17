# PIL Ω — META-ARBITER integration boundary

## Current implementation

- PIL selects PhD, No AI, Red Team, Artifact and OODA profiles.
- `POST /api/v1/pil/prepare` returns the normalized instruction envelope.
- `POST /api/v1/pil/execute` dispatches the envelope through `MetaArbiter`.
- `MetaArbiter` accepts provider adapters implementing the `ModelProvider` protocol.
- An empty registry returns HTTP 503. No placeholder or simulated answer is emitted.
- Provider candidates are returned separately; a synthesis policy is not yet implemented.

## Provider adapter contract

An adapter exposes a stable `name` and an async `generate(task, system_instructions)` method returning a `ProviderCandidate(provider, model, content)`.

The host application must register adapters only after:
1. credentials are supplied through a secret manager or protected environment;
2. tenant identity and authorization are enforced;
3. provider-specific data handling and retention are reviewed;
4. timeouts, retries, rate limits and cost ceilings are configured;
5. provider failures are isolated and logged without secrets;
6. human approval is required for external or irreversible actions.

## Next integration milestones

1. Implement provider adapters for the selected GPT, Claude and Gemini APIs.
2. Register adapters through FastAPI lifespan/dependency injection.
3. Add tenant-aware authentication and request-scoped provider policy.
4. Implement evidence-aware META-ARBITER synthesis and disagreement reporting.
5. Persist minimal audit events and cost/latency telemetry.
6. Add contract tests with mocked providers and end-to-end tests in a protected environment.

## Explicit non-claims

This integration boundary does not mean any model provider is connected. It does not store audit events, authenticate tenants, or execute tools. Do not expose the development API publicly until those controls are implemented.

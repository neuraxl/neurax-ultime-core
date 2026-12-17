# LÉVIATHAN Ω Core — Sprint 002

## Implemented primitives
- Persistent shared memory with namespaces and tags.
- Agent registry (registration only; no arbitrary code execution).
- Mission registry with an approval gate; new missions remain `awaiting_approval`.
- Persistent event bus envelope with event type, source, JSON payload, and UTC timestamp.
- Provider capability endpoint explicitly reports GPT/Claude/Gemini as not configured and external calls disabled.
- Identity endpoint explicitly reports authentication not configured.

## API
- `GET /api/v1/memory`, `POST /api/v1/memory` {content, namespace?, tags?}
- `GET /api/v1/agents`, `POST /api/v1/agents` {name, role?}
- `GET /api/v1/missions`, `POST /api/v1/missions` {title, objective}
- `GET /api/v1/providers`
- `GET /api/v1/identity`

Mission creation creates an OODA approval request. Approving it records the decision only; it does not execute the mission. Provider adapters, authentication, tenant boundaries, message delivery workers, and mission executors are intentionally not activated in this sprint.

## Event bus semantics
This first bus is a durable SQLite event log and envelope store, not a distributed broker. It provides the contract and persistence needed to add Redis Streams/NATS/Kafka later without pretending that cross-process delivery is already available.

## Production gates
Implement OIDC, RBAC/ABAC, per-tenant data isolation, signed service identities, idempotent consumers, retries/dead-letter handling, encrypted secrets, provider-specific consent, audit retention, and independent security review before external exposure.

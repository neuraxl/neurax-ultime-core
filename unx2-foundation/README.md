# UNX2 Ω / LÉVIATHAN Core — Sprint 001–010

Local-first supervised control plane for the interconnected digital universe.

## Delivered foundation
- Hybrid control dashboard, seven world registry entries and five governance pillars.
- SQLite audit ledger, shared memory, agent registry and supervised mission/approval lifecycle.
- PBKDF2-HMAC-SHA256 password hashing and HMAC-SHA256 bearer tokens.
- Organization registry and tenant membership checks.
- Tenant-scoped reads and writes for events, approvals, memory, agents, missions and bus events.
- Cross-tenant membership, memory and approval-isolation tests.
- Durable tenant-aware SQLite outbox for event delivery.
- Optional Redis Streams transport with per-tenant stream keys and a durable SQLite outbox.
- Standalone retry worker with exponential backoff and dead-letter status after 12 failed attempts.
- Tenant-scoped outbox telemetry, including pending, delivered, dead-letter and oldest pending timestamp.
- Optional WebSocket gateway that authenticates the first message and verifies organization membership before subscribing.
- Deterministic knowledge graph with tenant-isolated entities, typed relations, evidence/source provenance and one-hop neighborhood lookup.
- Authenticated graph API for entity upsert, relation creation, search, listing and neighborhood retrieval.
- Provider-neutral deterministic Meta-Arbiter with transparent scoring, risk flags, human-review thresholds and tenant-scoped decision history.
- Immutable text/Markdown/JSON artifact vault with append-only versions, SHA-256 integrity checks and tenant isolation.
- PHd Evidence Core: tenant-scoped source registry, claim hashes, provenance links, admin review history, contradiction flags and verified artifact/graph references.
- OODA Intelligence Core: structured observation/orientation/decision/action-proposal cycles, tenant-checked evidence and artifact references, and mandatory approval; no automatic execution.

## Local setup
Requires Python 3.11+.
```bash
cd unx2-foundation
python -m unittest discover -s backend -v
python backend/main.py
```
Open http://127.0.0.1:8088. In a second process, start the outbox worker when Redis is configured: `python backend/outbox_worker.py`.

Configure local identity before first startup:
```bash
export UNX2_BOOTSTRAP_USER=admin
export UNX2_BOOTSTRAP_PASSWORD='use-a-unique-password-of-14-characters-or-more'
export UNX2_AUTH_SECRET='at-least-32-random-characters-from-a-secret-manager'
```
The bootstrap admin is created once. Obtain a bearer token using `POST /api/v1/auth/login`. Requests may select an organization with `X-UNX2-Tenant`, but the server checks that the authenticated user is actually a member. The header never grants membership. Tokens expire after eight hours.

## Neural Bus — local-first mode
The API always writes events to the SQLite event log and tenant-aware outbox. Without Redis configured, the outbox remains durable and pending; the system reports `local_only`.

To enable Redis Streams:
```bash
pip install -r requirements-optional.txt
export UNX2_REDIS_URL=redis://127.0.0.1:6379/0
python backend/main.py
```
Events are persisted to the SQLite outbox by the API and dispatched by a separate worker to `unx2:tenant:<tenant_id>:events`. The worker records delivery only after Redis accepts the stream entry. Failed sends use exponential backoff (capped at five minutes); after 12 failures they move to a dead-letter state for operator review. The API request path never waits for Redis.

Authenticated API:
- `GET /api/v1/bus` — current organization's durable event history.
- `GET /api/v1/bus/status` — outbox and transport status.

## Optional WebSocket gateway
Run in a separate process after installing optional dependencies and enabling Redis:
```bash
export UNX2_REDIS_URL=redis://127.0.0.1:6379/0
python backend/websocket_gateway.py
``
Default bind is loopback `127.0.0.1:8090`. The client must send its first WebSocket message within ten seconds:
```json
{"token":"<bearer-token-without-the-Bearer-prefix>","tenant_id":"tenant-default"}
```
The gateway validates the signed token and server-side membership, then subscribes only to that tenant's Redis stream. It does not accept tenant identity from later event messages. The token is sent in the first message, not in the URL. Use TLS/WSS through a trusted reverse proxy before any remote use.

## API outline
- `GET /health`
- `GET /api/v1/overview`, `/worlds`, `/events`, `/bus`, `/bus/status`
- `GET /api/v1/approvals`, `/memory`, `/agents`, `/missions`, `/identity`, `/providers`, `/graph/entities`, `/graph/relations`, `/graph/neighborhood/{entity_id}`, `/arbiter/runs`, `/arbiter/runs/{id}`, `/artifacts`, `/artifacts/{id}`, `/artifacts/verify/{id}`, `/evidence/sources`, `/evidence/claims`, `/evidence/claims/{id}`, `/ooda/cycles`, `/ooda/cycles/{id}`
- `POST /api/v1/auth/login`
- `POST /api/v1/events`, `/memory`, `/agents`, `/missions`, `/ooda/proposals`, `/graph/entities`, `/graph/relations`, `/arbiter/evaluate`, `/artifacts`, `/evidence/sources`, `/evidence/claims`, `/evidence/links`, `/evidence/claims/{id}/review`, `/ooda/cycles`
- `POST /api/v1/approvals/{id}/decision`

All API data paths require authentication and organization membership, except the login endpoint. World registry and provider status are platform metadata, not tenant-owned records.


## Knowledge Graph API

Create or update an entity with `POST /api/v1/graph/entities`:

```json
{
  "entity_type": "project",
  "name": "LÉVIATHAN",
  "description": "Universal orchestration core",
  "properties": {"version": "Ω"},
  "source": "architecture-record"
}
```

Create a typed relation with `POST /api/v1/graph/relations` using `source_entity_id`, `relation_type`, `target_entity_id`, optional `evidence` and `source`. Entity names are normalized for case and whitespace within each tenant. Cross-tenant endpoints are rejected. `GET /api/v1/graph/entities?q=...` searches the current tenant; neighborhood lookup returns the selected entity and its directly connected entities. No automatic AI extraction is performed.


## META-ARBITER Ω — deterministic comparison

`POST /api/v1/arbiter/evaluate` accepts 2–8 candidate records. Each candidate supplies `source`, `answer`, optional `evidence` string references, `completeness` from 0 to 1, and optional `risk_flags`. The deterministic v1 score is transparent: completeness contributes up to 40 points, up to five declared evidence references contribute 8 points each, and the safety component starts at 20 points and is reduced by 15 per declared risk flag (floor zero). A leading score below 60, any risk flag on the leader, or a margin below 10 requires human review.

`GET /api/v1/arbiter/runs` lists the current tenant's saved comparisons; `GET /api/v1/arbiter/runs/{id}` retrieves one. Every run is stored with tenant scope and caller identity. The service does not call GPT, Claude, Gemini, or any other provider; candidate answers are supplied by the caller. Evidence references and completeness are declarations, not independently verified facts. Scores are triage aids, not truth probabilities or autonomous approvals. No consequential action is executed.

Example request:
```json
{
  "mode": "comparison",
  "candidates": [
    {"source":"model-a","answer":"Candidate response A","evidence":["source-1","source-2"],"completeness":0.9,"risk_flags":[]},
    {"source":"model-b","answer":"Candidate response B","evidence":["source-3"],"completeness":0.7,"risk_flags":["unverified-claim"]}
  ]
}
```


## ARTIFACT VAULT Ω — versioned deliverables

`POST /api/v1/artifacts` stores a text, Markdown or JSON artifact (maximum 8,000 UTF-8 bytes) with caller identity, metadata, creation time and SHA-256 digest. Reusing the same name creates the next immutable version; earlier versions remain retrievable by ID. `GET /api/v1/artifacts` lists the current tenant's artifact metadata, `GET /api/v1/artifacts/{id}` retrieves content and checks its digest, and `GET /api/v1/artifacts/verify/{id}` returns the integrity result. All access is tenant-scoped. This is a SQLite-backed text artifact vault, not a binary object store or external backup service.

Example:
```json
{
  "name": "architecture.md",
  "format": "markdown",
  "content": "# LÉVIATHAN Ω\\nSprint 008 deliverable",
  "metadata": {"project":"UNX2","classification":"internal"}
}
```

## PHd EVIDENCE CORE Ω — provenance and human validation

- `POST /api/v1/evidence/sources` registers a source with its type, title, locator, publisher, publication date, access date, source class (`primary`, `secondary`, `tertiary`, `unknown`) and user-declared reliability label. Reliability is metadata, not an objective score.
- `POST /api/v1/evidence/claims` creates a claim with a SHA-256 fingerprint. Claims start `unverified`.
- `POST /api/v1/evidence/links` links claims to sources as `supports`, `contradicts` or `context`; optional artifact and graph entity IDs are verified within the same tenant. Mixed support/contradiction links flag `review_required`, never an automatic truth verdict.
- `GET /api/v1/evidence/sources`, `GET /api/v1/evidence/claims` and `GET /api/v1/evidence/claims/{id}` return tenant-scoped provenance and review history.
- `POST /api/v1/evidence/claims/{id}/review` is admin-only and appends reviewer, rationale and status transition (`verified`, `contradicted`, `revoked`, `unverified`). Verification/contradiction requires a linked source.
- Checks are deterministic and local. No model interprets sources, checks external URLs, proves source quality or establishes scientific truth. Human review remains mandatory.

## OODA INTELLIGENCE CORE Ω — supervised decision cycles

`POST /api/v1/ooda/cycles` requires `observation` and `orientation` objects, a `decision` and a `proposed_action`. Optional evidence claim IDs, Meta-Arbiter run IDs and Artifact Vault IDs are validated within the same tenant; artifact integrity is checked. Every cycle creates a pending approval record and begins as `awaiting_approval`. `GET /api/v1/ooda/cycles` lists cycles; `GET /api/v1/ooda/cycles/{id}` retrieves one. An approved cycle becomes `approved_for_supervised_execution`; a rejected cycle becomes `rejected`. Approval never executes the action: `execution` remains `not_started`. This module records the operator's observation, orientation and decision; it does not infer, browse, execute tools or run agents.

## Operational truth and safety limits
- Redis Streams is optional and is not active unless `UNX2_REDIS_URL` is configured.
- WebSocket gateway is a separate optional process, not automatically started by the HTTP API.
- SQLite remains the graph source of truth in this sprint. The graph schema and API are implemented, but no Neo4j server or synchronization adapter is connected yet.
- No GPT, Claude or Gemini provider is configured; external AI calls remain disabled. Meta-Arbiter currently compares caller-supplied candidates only; provider adapters and live multi-model orchestration are not connected.
- Agent registry is metadata only. Missions are not executed; approval changes state only.
- The WebSocket gateway currently supports authenticated one-way event delivery, not client commands. Redis Streams retention is capped per tenant stream; replay from the beginning and consumer-group acknowledgement are not yet implemented.

This is a development foundation, not production-ready. Before public deployment: managed identity/OIDC, TLS/WSS, rate limits, hardened secrets and rotation, Redis ACL/TLS, monitoring, backup/restore drills, threat model and independent penetration testing.

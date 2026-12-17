# UNX2 Ω / LÉVIATHAN Core — Sprint 001–005

Local-first supervised control plane for the interconnected digital universe.

## Delivered foundation
- Hybrid control dashboard, seven world registry entries and five governance pillars.
- SQLite audit ledger, shared memory, agent registry and supervised mission/approval lifecycle.
- PBKDF2-HMAC-SHA256 password hashing and HMAC-SHA256 bearer tokens.
- Organization registry and tenant membership checks.
- Tenant-scoped reads and writes for events, approvals, memory, agents, missions and bus events.
- Cross-tenant membership, memory and approval-isolation tests.
- Durable tenant-aware SQLite outbox for event delivery.
- Optional Redis Streams transport with per-tenant stream keys.
- Optional WebSocket gateway that authenticates the first message and verifies organization membership before subscribing.

## Local setup
Requires Python 3.11+.
```bash
cd unx2-foundation
python -m unittest discover -s backend -v
python backend/main.py
```
Open http://127.0.0.1:8088.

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
Events are dispatched to `unx2:tenant:<tenant_id>:events`. The dispatcher records delivery only after Redis accepts the stream entry. Failed sends remain pending for a later retry. This first version attempts dispatch when publishing and does not yet include a dedicated background retry worker, consumer groups, replay tooling or dead-letter queue.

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
- `GET /api/v1/approvals`, `/memory`, `/agents`, `/missions`, `/identity`, `/providers`
- `POST /api/v1/auth/login`
- `POST /api/v1/events`, `/memory`, `/agents`, `/missions`, `/ooda/proposals`
- `POST /api/v1/approvals/{id}/decision`

All API data paths require authentication and organization membership, except the login endpoint. World registry and provider status are platform metadata, not tenant-owned records.

## Operational truth and safety limits
- Redis Streams is optional and is not active unless `UNX2_REDIS_URL` is configured.
- WebSocket gateway is a separate optional process, not automatically started by the HTTP API.
- SQLite remains the local source of truth. There is no distributed database or Neo4j graph memory in this sprint.
- No GPT, Claude or Gemini provider is configured; external AI calls remain disabled.
- Agent registry is metadata only. Missions are not executed; approval changes state only.
- The WebSocket gateway currently supports authenticated one-way event delivery, not client commands.

This is a development foundation, not production-ready. Before public deployment: managed identity/OIDC, TLS/WSS, rate limits, hardened secrets and rotation, background retry worker, Redis ACL/TLS, monitoring, backup/restore drills, threat model and independent penetration testing.

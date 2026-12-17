# UNX2 Ω / LÉVIATHAN Core — Sprint 001–002

Local-first foundation and supervised control plane for the interconnected digital universe.

## Delivered
- Hybrid 2D control dashboard and conceptual universe map.
- Seven world registry entries and five foundational pillars.
- SQLite audit ledger and persistent event envelope store.
- Shared memory with namespaces and tags.
- Agent registry (registration only; no arbitrary code execution).
- Mission registry with OODA human-approval gate.
- Provider status endpoint for OpenAI, Anthropic and Google; no provider configured and no external AI calls made.
- Python standard-library unit tests and GitHub Actions workflow.

## Authentication (local foundation)
Set these environment variables before starting the service:
```bash
export UNX2_BOOTSTRAP_USER=admin
export UNX2_BOOTSTRAP_PASSWORD='use-a-unique-password-of-14-characters-or-more'
export UNX2_AUTH_SECRET='generate-at-least-32-random-characters-here'
```
The bootstrap admin is created once if the username does not exist. Obtain a bearer token with `POST /api/v1/auth/login` using `{username,password}`. Send `Authorization: Bearer <access_token>` on API requests. Tokens expire after 8 hours. Passwords use PBKDF2-HMAC-SHA256; tokens use HMAC-SHA256. This is a first local identity layer, not a substitute for OIDC, tenant isolation, TLS, rate limiting or production secret management.

## Run locally
Requires Python 3.11+.
```bash
cd unx2-foundation
python -m unittest discover -s backend -v
python backend/main.py
```
Open http://127.0.0.1:8088.

## Docker
```bash
docker compose up --build
```
Port is bound to loopback. Data persists in the `unx2_data` volume.

## API
- `GET /health`, `GET /api/v1/overview`
- `GET /api/v1/worlds`, `GET /api/v1/events`, `GET /api/v1/bus`
- `GET /api/v1/approvals`, `GET /api/v1/memory`, `GET /api/v1/agents`, `GET /api/v1/missions`
- `POST /api/v1/auth/login` (public login endpoint)
- `GET /api/v1/identity`, `GET /api/v1/providers` (authenticated)
- `POST /api/v1/events` {kind?, message}
- `POST /api/v1/memory` {content, namespace?, tags?}
- `POST /api/v1/agents` {name, role?}
- `POST /api/v1/missions` {title, objective}
- `POST /api/v1/ooda/proposals` {title, detail}
- `POST /api/v1/approvals/{id}/decision` {decision: approved|rejected}

## Limits and safety
Development foundation, not production-ready. Event bus is a durable SQLite event log, not a distributed broker. Identity is not yet authenticated. Provider adapters are not configured. Mission approval changes state to `approved_for_supervised_execution` but does not execute code or call an external system.

Do not expose publicly. Production gates: OIDC, RBAC/ABAC, tenant isolation, TLS, CSRF, rate limiting, encrypted secrets, migrations, backups, monitoring, retry/dead-letter semantics, broker deployment, threat model, penetration test and recovery runbook.


## Multi-tenant migration — Sprint 004 (foundation stage)

Startup now creates an organizations registry, tenant memberships, and tenant_id columns/indexes for events, approvals, memory, agents, missions and the durable event log. Existing records are migrated into the default organization. The bootstrap administrator receives membership in that default organization.

**Important:** this is the schema/migration foundation only. Existing API reads and writes are not yet fully tenant-scoped, so this branch is not safe for multiple organizations or public multi-tenant exposure. The next integration step must derive the active tenant from the authenticated identity and enforce tenant filters on every read, insert, update and approval decision, with cross-tenant isolation tests.

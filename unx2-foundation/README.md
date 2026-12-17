# UNX2 Ω Foundation — Sprint 001

Local-first foundation for the interconnected digital universe. This is an additive, isolated package inside the existing `neurax-ultime-core` repository; it does not replace the existing MQTT broker or API.

## Delivered
- 2D control dashboard + animated/diagrammatic universe map.
- Seven world registry entries and five foundational pillars.
- SQLite event ledger and approval queue.
- OODA proposal workflow: proposals are inert until a human approves or rejects them.
- No external AI SDK, provider, model call, or credential.
- Automated standard-library tests.

## Run locally
Requires Python 3.11+.

```bash
cd unx2-foundation
python -m unittest discover -s backend -v
python backend/main.py
```

Open http://127.0.0.1:8088. API health: http://127.0.0.1:8088/health. OpenAPI is not used in this minimal local-first service.

## Docker
```bash
docker compose up --build
```
Open http://127.0.0.1:8088. Data persists in the `unx2_data` volume.

## API
- `GET /health`
- `GET /api/v1/overview`
- `GET /api/v1/worlds`
- `GET /api/v1/events`
- `GET /api/v1/approvals`
- `POST /api/v1/ooda/proposals` body: `{"title":"...","detail":"..."}`
- `POST /api/v1/approvals/{id}/decision` body: `{"decision":"approved"}` or `{"decision":"rejected"}`

## Safety boundary
This sprint is a development foundation, not a production security boundary. The server binds to loopback by default. The Docker Compose port is also bound to 127.0.0.1. Do not expose it publicly: authentication, tenant isolation, TLS termination, CSRF protection, rate limiting, backups, monitoring, and production secrets must be implemented and independently tested before public deployment. Approving a proposal records a decision only; it does not execute an external operation.

## Architecture
See [ARCHITECTURE.md](docs/ARCHITECTURE.md).

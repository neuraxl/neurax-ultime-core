# NeuraX Ultime Core (UNX2)

Core services for the NeuraX / UNX2 ecosystem.

## Services

- **MQTT broker:** existing Aedes broker, retained as an independent service on port 1883.
- **UNX2 API:** additive FastAPI service on port 8000.
- **LÉVIATHAN SENTINEL Control Center:** Docker-native Nginx dashboard on port 3000.
- **PostgreSQL 16:** persistent relational data service.
- **Redis 7:** cache and coordination service.

The Sentinel dashboard is served independently and reverse-proxies API requests over the private Compose network. The existing Node.js broker entry point remains `server/broker.js`.

## Local development

1. Copy `.env.example` to `.env`.
2. Replace `POSTGRES_PASSWORD` with a strong local secret.
3. Set `SENTINEL_INGESTION_TOKEN`, `SENTINEL_READ_TOKEN` and `SENTINEL_APPROVAL_TOKEN` to three different long random secrets.
4. Validate the configuration: `docker compose config --quiet`.
5. Build and start the stack: `docker compose up --build -d`.
6. Open `http://localhost:3000`.
7. Check API liveness at `http://localhost:3000/health/live`.
8. Check dependencies at `http://localhost:3000/health/ready`.
9. Open API documentation at `http://localhost:3000/docs`.

Protected dashboard views require the read-only `SENTINEL_READ_TOKEN`. Event-producing agents use the separate `SENTINEL_INGESTION_TOKEN`. Both use the `X-Sentinel-Token` header and must never be the same. The dashboard token is held in page memory only.

Default host ports: dashboard 3000, MQTT 1883, API 8000 and Prometheus 9090 (localhost only). PostgreSQL and Redis are internal to the Compose network and are not published to the host.

## LÉVIATHAN SENTINEL Ω

Sprint 001 adds the Sentinel event API and PostgreSQL event ledger. Sprint 002 adds the Docker-native read-only dashboard with module registry, event filters, overview counters and connector status.

See [Sprint 001](docs/SENTINEL_SPRINT_001.md), [Sprint 002](docs/SENTINEL_SPRINT_002.md) and [Complete prototype](docs/SENTINEL_PROTOTYPE.md).

## EMOTION FACTORY

EMOTION FACTORY is planned as an independently branded commercial module running on UNX2 shared infrastructure. Its initial API module registry entry is present; CRM, customer data, billing, and external actions are intentionally not enabled yet.

Before enabling commercial workflows, implement and test:
- authentication and role-based authorization;
- tenant isolation and database migrations;
- audit logging and consent records;
- secret management for third-party integrations;
- approval gates for outbound messages, contracts, charges, ad spend, and publication.

## Security notice

This Compose configuration is for local development only. Do not deploy publicly with example credentials. Production requires user authentication, TLS, secret rotation, network policy, backups, migrations, monitoring, rate limiting and independent security review. External AI and monitoring providers are not claimed to be connected until real adapters and health checks are implemented.


## LÉVIATHAN SENTINEL Ω — complete prototype

See [prototype architecture, endpoints and sequential test plan](docs/SENTINEL_PROTOTYPE.md) and [backup operations](docs/BACKUP_OPERATIONS.md).

- Docker Compose stack: FastAPI, PostgreSQL, Redis, MQTT, Nginx dashboard and Prometheus.
- Independent ingestion, dashboard-read and human-approval secrets.
- Server telemetry adapters for Windows Exporter and node-exporter.
- Data Guard SHA-256 backup manifest verification and Windows PowerShell backup script.
- Human approval register records decisions only; it never executes infrastructure commands.
- Provider-neutral deterministic rule engine; no external AI provider is falsely represented as connected.
- Automated API tests and Compose validation in GitHub Actions.

This is a development prototype. Verify the GitHub Actions checks and perform the documented local Docker tests before production use.

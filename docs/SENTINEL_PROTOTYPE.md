# LÉVIATHAN SENTINEL Ω — Complete Prototype

## Included services
- FastAPI central API, PostgreSQL event and approval ledgers, Redis readiness check.
- Docker-native Nginx Control Center.
- Prometheus metrics endpoint and Prometheus server.
- Provider-neutral, deterministic recommendation adapter (not an external LLM).
- Separate ingestion, dashboard-read and human-approval secrets.
- Read-only dashboard and approval queue; approvals never execute commands.
- Data Guard backup-manifest SHA-256 verification endpoint.
- Optional Wazuh health adapter.

## Correct local startup
1. Copy `.env.example` to `.env`.
2. Set a unique PostgreSQL password and three different random secrets.
3. Run `docker compose config --quiet` to validate Compose syntax.
4. Run `docker compose build`.
5. Run `docker compose up -d`.
6. Open `http://localhost:3000`; use the read token.
7. Verify `http://localhost:3000/health/live` and `/health/ready`.

## Endpoints
- `GET /health/live`, `GET /health/ready`
- `GET /metrics` (Prometheus scrape endpoint)
- `GET /api/v1/sentinel/modules`
- `POST /api/v1/sentinel/events` (ingestion token)
- `GET /api/v1/sentinel/events`, `GET /api/v1/sentinel/overview` (read token)
- `GET /api/v1/sentinel/connectors`
- `GET /api/v1/sentinel/metrics/server`
- `GET /api/v1/sentinel/metrics/power`
- `GET /api/v1/sentinel/data-guard/status`
- `POST /api/v1/sentinel/ai/analyze` (deterministic rules, not LLM)
- `POST /api/v1/sentinel/approvals` (ingestion token)
- `GET /api/v1/sentinel/approvals` (read token)
- `POST /api/v1/sentinel/approvals/{id}/decision` (approval token)

## Test plan (run one by one)
1. Compose syntax and required environment variables.
2. API image build and dependency installation.
3. PostgreSQL and Redis readiness.
4. API liveness/readiness.
5. Token separation (read, ingest, approval).
6. Event ingestion, persistence, filters and overview.
7. Approval creation, decision and replay rejection; no action execution.
8. Prometheus API and host exporter telemetry.
9. Data Guard backup manifest checksum.
10. Wazuh health adapter and provider-neutral analysis.
11. Dashboard browser and reverse-proxy smoke tests.
12. Restart, persistence and recovery tests.

CI runs API integration/security tests against real PostgreSQL and Redis services, validates the Compose model and builds the application containers. The local Docker startup, physical Windows Exporter, hardware sensors and restore drill still require a run on the target PC.

## Important limitations
- Prometheus is included and preconfigured to scrape Windows Exporter at host.docker.internal:9182 and node-exporter at host.docker.internal:9100. On Windows, install Prometheus Windows Exporter on the host and permit access from Docker Desktop. No host values are fabricated when the exporter is absent.
- Power/cooling values require hardware telemetry exposed as Prometheus series (e.g. hwmon); otherwise the API reports sensors_not_available.
- Wazuh remains optional and is only marked connected after a configured health URL and bearer token pass a real HTTP check.
- Data Guard verifies a supplied backup manifest and SHA-256 checksum. Create a local backup with `scripts/backup-postgres.ps1`; it does not yet schedule backups automatically.
- AI Arbiter currently uses transparent deterministic rules; no external AI provider is called.
- Human approval records decisions only. No infrastructure command is executed.
- This is a development prototype, not a production-certified security platform. Production requires SSO/RBAC, TLS, network segmentation, secrets management, backup/restore drills, alert escalation, rate limits and independent security assessment.

## Validation evidence
Do not mark the prototype operational until GitHub Actions passes and the local Docker smoke tests are completed. A successful static file write is not a runtime test.

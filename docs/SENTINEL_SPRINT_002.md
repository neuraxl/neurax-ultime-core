# LÉVIATHAN SENTINEL Ω — Sprint 002: Docker Control Center

## Decisions
- Docker-native deployment, independent of Vercel.
- Hybrid security policy: automate low-risk workflows; require human approval for sensitive actions.
- Provider-neutral AI architecture.
- Dashboard-first delivery.

## Deliverable
A responsive French-language, read-only dashboard served by Nginx in Docker. Nginx reverse-proxies health and API requests to FastAPI over the private Compose network.

## Run locally
1. Copy `.env.example` to `.env`.
2. Set a strong unique `POSTGRES_PASSWORD`.
3. Set `SENTINEL_INGESTION_TOKEN` to a long random secret. Never commit it.
4. Run `docker compose up --build -d`.
5. Open `http://localhost:3000`.
6. Paste the read-only `SENTINEL_READ_TOKEN` into the dashboard access field. Producers use the separate ingestion token.

The dashboard refreshes every 15 seconds and displays API readiness, event counters, the six-module registry, severity/module-filtered events and backend connector states.

## Security boundaries
- Dashboard is read-only. It exposes no host commands, firewall changes, shutdowns, account changes or destructive actions.
- Dashboard reads use a dedicated `SENTINEL_READ_TOKEN`; event ingestion uses `SENTINEL_INGESTION_TOKEN`. They must be different secrets.
- The dashboard token is held in page memory only; it is not stored in localStorage, sessionStorage or cookies.
- PostgreSQL and Redis remain private to the Compose network.
- Connector status comes from the API. Prometheus, Wazuh, Grafana and AI providers remain not configured until real adapters and health checks exist.
- Module cards describe the software registry, not proof of live monitoring.
- Current API access uses a shared token, not production identity/RBAC. Production requires SSO/OIDC, roles, TLS, rate limiting, secret rotation, backups and independent security review.
- Hybrid action approval is a future policy; this sprint exposes no operational actions.

## Architecture
Browser -> Nginx dashboard -> FastAPI -> PostgreSQL. Redis and the existing Aedes MQTT broker remain separate services.

## Acceptance checks
- Nginx serves the dashboard container.
- `/health/ready` proxies to FastAPI.
- Protected Sentinel endpoints receive `X-Sentinel-Token`.
- Token is not persisted in browser storage.
- Modules and connector states are rendered from API responses.
- Event queries are bounded to 100 records.
- Responsive layout supports desktop and mobile.

## Not delivered in this sprint
Prometheus live metrics, Wazuh alerts, Grafana embedding, physical BMS sensors, AI adapters, human approval workflow, SSO/RBAC and production TLS.

# LÉVIATHAN SENTINEL Ω — Sprint 001

## Objective

Add a secure, additive event-ingestion foundation to the existing UNX2 FastAPI service without replacing the Aedes MQTT broker or exposing PostgreSQL/Redis ports.

## Delivered in Sprint 001

- Six-module registry: SERVER WATCH, CYBER DEFENSE, DATA GUARD, POWER & COOLING, AI ARBITER, AUDIT CORE.
- PostgreSQL event ledger with UUID identifiers, JSONB details and indexes.
- Authenticated event ingestion using the `X-Sentinel-Token` header.
- Authenticated event listing, severity filtering and overview endpoints.
- Explicit connector states: PostgreSQL connected; Prometheus, Wazuh, Grafana and AI providers not configured.
- Startup schema initialization for the initial foundation.

## API

- `GET /health/live`
- `GET /health/ready`
- `GET /api/v1/sentinel/modules`
- `POST /api/v1/sentinel/events`
- `GET /api/v1/sentinel/events?module=server-watch&severity=high&limit=50`
- `GET /api/v1/sentinel/overview`

The POST `/api/v1/sentinel/events` route requires `X-Sentinel-Token` using `SENTINEL_INGESTION_TOKEN`. GET routes require the same header using a separate `SENTINEL_READ_TOKEN`. Configure two distinct long random secrets. If the relevant secret is absent, that access mode fails closed with HTTP 503. Never commit either token.

Example event body:

```json
{
  "module": "server-watch",
  "source": "node-01",
  "event_type": "cpu.threshold",
  "severity": "high",
  "message": "CPU usage exceeded the configured threshold",
  "details": { "cpu_percent": 94.2, "threshold_percent": 90 }
}
```

## Security boundaries

- This sprint records events; it does not claim to detect threats by itself.
- Prometheus, Wazuh, Grafana and AI integrations are not connected yet.
- No server commands, firewall changes, shutdowns, account changes or destructive actions are exposed.
- AI providers cannot execute infrastructure actions.
- Production deployment still requires identity and role management, TLS, secret management, migrations, backups, rate limiting, network restrictions, audit hardening and independent security review.

## Next sprints

1. SERVER WATCH: Prometheus exporters and host inventory, with verified metric provenance.
2. CYBER DEFENSE: Wazuh integration and normalized security alerts.
3. DATA GUARD: backup verification, encryption posture and access-policy inventory.
4. POWER & COOLING: SNMP/Modbus/BMS telemetry through read-only adapters.
5. AI ARBITER: provider-neutral analysis interface; recommendations only.
6. AUDIT CORE: append-only audit trail, retention policy and export.
7. Next.js control center with role-based access and live updates.

## Acceptance criteria

- API liveness and readiness return correct results.
- Sentinel routes reject requests without a configured token.
- Valid token permits event ingestion and retrieval.
- Invalid module/severity/payload is rejected.
- Database unavailability causes readiness to report degraded.
- No external connector is represented as operational before a real health check succeeds.

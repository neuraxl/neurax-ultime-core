# UNX2 Ω — Technical Architecture / Sprint 001

## System boundary
UNX2 Ω is the universe-level control plane. LÉVIATHAN is intended to become the orchestration core. This sprint establishes a local-first registry, audit trail, proposal queue, and hybrid control interface. Existing repository services remain untouched.

## Logical layers
1. Experience: responsive dashboard and universe graph visualization.
2. Control plane: worlds registry, pillar registry, OODA proposal and approval API.
3. Governance: human approval gate; decisions are immutable state transitions from pending to approved/rejected.
4. Evidence: SQLite event ledger with UTC timestamps.
5. Runtime: Python standard library HTTP server; Docker packaging.

## Five pillars
- PHd: research workflow metadata and evidence handling (workflow integration planned).
- NO AI: deterministic services only; no external AI dependency or network call in this sprint.
- RED TEAM: reserved for authorized, isolated defensive exercises; no offensive execution is implemented.
- ARTIFACT: registry and delivery workflows planned; this sprint establishes the platform record.
- OODA: observe/orient/decide/act proposal path. The current implementation captures proposals and human decisions; it does not execute downstream actions.

## Interconnection contract
Worlds are registered by stable IDs. Future services should integrate through versioned HTTP APIs and an event envelope containing event ID, type, source, timestamp, tenant, correlation ID, and payload. Tenant and correlation fields are reserved for the authenticated multi-tenant phase; do not infer or trust them from clients until the identity layer exists.

## Trust and autonomy
Default autonomy is supervised. Proposal creation is non-executing. Approval records consent only and cannot trigger arbitrary commands. Any future executor must use a per-action allowlist, least privilege, idempotency keys, audit logging, explicit scopes, and a separate human approval token.

## Production gates
Before public exposure: OIDC/OAuth authentication, RBAC/ABAC, tenant isolation and database migrations, HTTPS, secure headers, CSRF protection, rate limiting, secrets manager, backup/restore test, observability, dependency scanning, threat model, penetration test, and disaster recovery runbook.

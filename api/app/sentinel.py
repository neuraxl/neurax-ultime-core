from __future__ import annotations

import hmac
import json
import os
from datetime import datetime
from typing import Any
from uuid import UUID, uuid4

from fastapi import APIRouter, Depends, Header, HTTPException, Query, Request, status
from pydantic import BaseModel, Field
from sqlalchemy import text

router = APIRouter(prefix="/api/v1/sentinel", tags=["sentinel"])

MODULES = [
    {"id": "server-watch", "name": "SERVER WATCH", "responsibility": "Surveillance des serveurs", "state": "foundation"},
    {"id": "cyber-defense", "name": "CYBER DEFENSE", "responsibility": "Détection des cybermenaces", "state": "planned"},
    {"id": "data-guard", "name": "DATA GUARD", "responsibility": "Protection des données", "state": "planned"},
    {"id": "power-cooling", "name": "POWER & COOLING", "responsibility": "Surveillance énergétique", "state": "planned"},
    {"id": "ai-arbiter", "name": "AI ARBITER", "responsibility": "Analyse multi-IA", "state": "planned"},
    {"id": "audit-core", "name": "AUDIT CORE", "responsibility": "Historique et traçabilité", "state": "foundation"},
]


class SentinelEventIn(BaseModel):
    module: str = Field(min_length=2, max_length=64)
    source: str = Field(min_length=1, max_length=128)
    event_type: str = Field(min_length=2, max_length=96)
    severity: str = Field(default="info", pattern="^(info|low|medium|high|critical)$")
    message: str = Field(min_length=1, max_length=2000)
    details: dict[str, Any] = Field(default_factory=dict)
    occurred_at: datetime | None = None


async def _validate_sentinel_token(provided: str | None, setting: str, purpose: str) -> None:
    expected = os.getenv(setting, "")
    if not expected:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=f"Sentinel {purpose} access is disabled: configure {setting}.",
        )
    if not provided or not hmac.compare_digest(provided, expected):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid Sentinel token.")


async def require_sentinel_token(
    x_sentinel_token: str | None = Header(default=None, alias="X-Sentinel-Token"),
) -> None:
    await _validate_sentinel_token(x_sentinel_token, "SENTINEL_INGESTION_TOKEN", "ingestion")


async def require_sentinel_read_token(
    x_sentinel_token: str | None = Header(default=None, alias="X-Sentinel-Token"),
) -> None:
    await _validate_sentinel_token(x_sentinel_token, "SENTINEL_READ_TOKEN", "read")


async def ensure_sentinel_schema(engine: Any) -> None:
    async with engine.begin() as connection:
        await connection.execute(text("""
            CREATE TABLE IF NOT EXISTS sentinel_events (
                id UUID PRIMARY KEY,
                module VARCHAR(64) NOT NULL,
                source VARCHAR(128) NOT NULL,
                event_type VARCHAR(96) NOT NULL,
                severity VARCHAR(16) NOT NULL,
                message VARCHAR(2000) NOT NULL,
                details JSONB NOT NULL DEFAULT '{}'::jsonb,
                occurred_at TIMESTAMPTZ NOT NULL,
                received_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
            )
        """))
        await connection.execute(text("""
            CREATE INDEX IF NOT EXISTS ix_sentinel_events_received
            ON sentinel_events (received_at DESC)
        """))
        await connection.execute(text("""
            CREATE INDEX IF NOT EXISTS ix_sentinel_events_module_severity
            ON sentinel_events (module, severity)
        """))


@router.get("/modules", dependencies=[Depends(require_sentinel_read_token)])
async def get_modules() -> dict[str, Any]:
    return {"platform": "LÉVIATHAN SENTINEL Ω", "modules": MODULES}


@router.post("/events", status_code=status.HTTP_201_CREATED, dependencies=[Depends(require_sentinel_token)])
async def ingest_event(payload: SentinelEventIn, request: Request) -> dict[str, Any]:
    allowed = {item["id"] for item in MODULES}
    if payload.module not in allowed:
        raise HTTPException(status_code=422, detail="Unknown Sentinel module.")
    event_id = uuid4()
    occurred_at = payload.occurred_at or datetime.now().astimezone()
    async with request.app.state.engine.begin() as connection:
        await connection.execute(
            text("""
                INSERT INTO sentinel_events
                (id, module, source, event_type, severity, message, details, occurred_at)
                VALUES (:id, :module, :source, :event_type, :severity, :message,
                        CAST(:details AS jsonb), :occurred_at)
            """),
            {
                "id": event_id,
                "module": payload.module,
                "source": payload.source,
                "event_type": payload.event_type,
                "severity": payload.severity,
                "message": payload.message,
                "details": json.dumps(payload.details, ensure_ascii=False),
                "occurred_at": occurred_at,
            },
        )
    return {"accepted": True, "event_id": str(event_id), "status": "recorded"}


@router.get("/events", dependencies=[Depends(require_sentinel_read_token)])
async def list_events(
    request: Request,
    module: str | None = Query(default=None, max_length=64),
    severity: str | None = Query(default=None, pattern="^(info|low|medium|high|critical)$"),
    limit: int = Query(default=50, ge=1, le=200),
) -> dict[str, Any]:
    conditions = []
    params: dict[str, Any] = {"limit": limit}
    if module:
        conditions.append("module = :module")
        params["module"] = module
    if severity:
        conditions.append("severity = :severity")
        params["severity"] = severity
    where = " WHERE " + " AND ".join(conditions) if conditions else ""
    async with request.app.state.engine.connect() as connection:
        result = await connection.execute(
            text(f"""
                SELECT id, module, source, event_type, severity, message, details,
                       occurred_at, received_at
                FROM sentinel_events{where}
                ORDER BY received_at DESC
                LIMIT :limit
            """),
            params,
        )
        rows = result.mappings().all()
    return {
        "count": len(rows),
        "events": [
            {
                **dict(row),
                "id": str(row["id"]),
                "details": row["details"],
                "occurred_at": row["occurred_at"].isoformat(),
                "received_at": row["received_at"].isoformat(),
            }
            for row in rows
        ],
    }


@router.get("/overview", dependencies=[Depends(require_sentinel_read_token)])
async def overview(request: Request) -> dict[str, Any]:
    async with request.app.state.engine.connect() as connection:
        total = await connection.execute(text("SELECT COUNT(*) FROM sentinel_events"))
        critical = await connection.execute(
            text("SELECT COUNT(*) FROM sentinel_events WHERE severity = 'critical' AND received_at > NOW() - INTERVAL '24 hours'")
        )
        recent = await connection.execute(
            text("SELECT COUNT(*) FROM sentinel_events WHERE received_at > NOW() - INTERVAL '24 hours'")
        )
        grouped = await connection.execute(
            text("SELECT severity, COUNT(*) AS total FROM sentinel_events GROUP BY severity")
        )
    return {
        "platform": "LÉVIATHAN SENTINEL Ω",
        "mode": "event-ingestion-foundation",
        "total_events": total.scalar_one(),
        "events_last_24h": recent.scalar_one(),
        "critical_events_last_24h": critical.scalar_one(),
        "events_by_severity": {row["severity"]: row["total"] for row in grouped.mappings()},
        "connectors": {
            "postgresql": "connected",
            "prometheus": "not_configured",
            "wazuh": "not_configured",
            "grafana": "not_configured",
            "ai_providers": "not_configured",
        },
        "note": "A connector is only marked connected after real credentials, telemetry and health checks are configured.",
    }

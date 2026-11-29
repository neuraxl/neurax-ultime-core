from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
from typing import Any

import httpx
from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, Field
from sqlalchemy import text

from .sentinel import require_sentinel_read_token

router = APIRouter(prefix="/api/v1/sentinel", tags=["sentinel-integrations"])


async def _prom_query(query: str) -> list[dict[str, Any]]:
    base = os.getenv("PROMETHEUS_URL", "http://prometheus:9090").rstrip("/")
    try:
        async with httpx.AsyncClient(timeout=3.0) as client:
            response = await client.get(f"{base}/api/v1/query", params={"query": query})
            response.raise_for_status()
            body = response.json()
        if body.get("status") != "success":
            raise RuntimeError("Prometheus query did not return success.")
        return body.get("data", {}).get("result", [])
    except (httpx.HTTPError, ValueError, RuntimeError) as exc:
        raise HTTPException(status_code=503, detail=f"Prometheus unavailable: {type(exc).__name__}") from exc


def _metric_value(results: list[dict[str, Any]]) -> float | None:
    if not results:
        return None
    try:
        return float(results[0]["value"][1])
    except (KeyError, IndexError, TypeError, ValueError):
        return None


@router.get("/connectors", dependencies=[Depends(require_sentinel_read_token)])
async def connector_status(request: Request) -> dict[str, Any]:
    status_map: dict[str, str] = {"postgresql": "connected", "redis": "unknown", "prometheus": "unavailable",
                                  "wazuh": "not_configured", "grafana": "not_configured",
                                  "ai_providers": "provider_neutral_adapter_ready"}
    try:
        await request.app.state.redis.ping()
        status_map["redis"] = "connected"
    except Exception:
        status_map["redis"] = "unavailable"
    prometheus_url = os.getenv("PROMETHEUS_URL", "http://prometheus:9090").rstrip("/")
    try:
        async with httpx.AsyncClient(timeout=2.5) as client:
            response = await client.get(f"{prometheus_url}/-/ready")
            status_map["prometheus"] = "connected" if response.is_success else "unavailable"
    except httpx.HTTPError:
        status_map["prometheus"] = "unavailable"
    wazuh_url = os.getenv("WAZUH_HEALTH_URL", "").strip()
    wazuh_token = os.getenv("WAZUH_API_TOKEN", "").strip()
    if wazuh_url and wazuh_token:
        try:
            async with httpx.AsyncClient(timeout=3.0) as client:
                response = await client.get(wazuh_url, headers={"Authorization": f"Bearer {wazuh_token}"})
                status_map["wazuh"] = "connected" if response.is_success else "unavailable"
        except httpx.HTTPError:
            status_map["wazuh"] = "unavailable"
    return {"connectors": status_map, "checked": True}


@router.get("/metrics/server", dependencies=[Depends(require_sentinel_read_token)])
async def server_metrics() -> dict[str, Any]:
    queries = {
        "cpu_percent": '100 * (1 - avg(rate(node_cpu_seconds_total{mode="idle"}[5m]))) or 100 * (1 - avg(rate(windows_cpu_time_total{mode="idle"}[5m])))',
        "memory_percent": '100 * (1 - node_memory_MemAvailable_bytes / node_memory_MemTotal_bytes) or 100 * (1 - windows_memory_available_bytes / windows_cs_physical_memory_bytes)',
        "load_1m": "node_load1 or windows_system_processor_queue_length",
        "host_up": 'max(up{job=~"node-exporter|windows-exporter"})',
    }
    metrics = {key: _metric_value(await _prom_query(query)) for key, query in queries.items()}
    available = metrics["host_up"] == 1.0
    return {"source": "Prometheus / node-exporter", "status": "available" if available else "no_host_exporter_data",
            "metrics": metrics, "note": "No values are fabricated; null means the exporter has not supplied a sample."}


@router.get("/metrics/power", dependencies=[Depends(require_sentinel_read_token)])
async def power_metrics() -> dict[str, Any]:
    queries = {"temperature_celsius": "node_hwmon_temp_celsius",
               "power_supply_watts": "node_power_supply_power_watts",
               "voltage_volts": "node_power_supply_voltage_volts"}
    data = {key: await _prom_query(query) for key, query in queries.items()}
    available = any(data.values())
    return {"source": "Prometheus / node-exporter hwmon",
            "status": "available" if available else "sensors_not_available",
            "metrics": data, "note": "Sensor support depends on host hardware and exporter permissions."}


@router.get("/data-guard/status", dependencies=[Depends(require_sentinel_read_token)])
async def data_guard_status(request: Request) -> dict[str, Any]:
    async with request.app.state.engine.connect() as connection:
        size = await connection.execute(text("SELECT pg_database_size(current_database())"))
        db_bytes = size.scalar_one()
    manifest_path = os.getenv("BACKUP_MANIFEST_PATH", "/backups/manifest.json")
    backup: dict[str, Any] = {"status": "not_configured", "verified": False}
    path = Path(manifest_path)
    if path.is_file():
        try:
            manifest = json.loads(path.read_text(encoding="utf-8-sig"))
            filename, expected = manifest["file"], manifest["sha256"]
            backup_file = (path.parent / filename).resolve()
            if path.parent.resolve() not in backup_file.parents:
                raise ValueError("Backup path escapes manifest directory.")
            digest = hashlib.sha256(backup_file.read_bytes()).hexdigest()
            backup = {"status": "verified" if digest == expected else "checksum_mismatch",
                      "verified": digest == expected, "file": filename}
        except (OSError, ValueError, KeyError, json.JSONDecodeError):
            backup = {"status": "invalid_manifest", "verified": False}
    return {"database": "connected", "database_size_bytes": db_bytes, "backup": backup}


class AnalysisInput(BaseModel):
    module: str = Field(min_length=2, max_length=64)
    severity: str = Field(pattern="^(info|low|medium|high|critical)$")
    message: str = Field(min_length=1, max_length=2000)


@router.post("/ai/analyze", dependencies=[Depends(require_sentinel_read_token)])
async def analyze_event(payload: AnalysisInput) -> dict[str, Any]:
    recommendations = []
    if payload.severity in {"critical", "high"}:
        recommendations.extend([
            "Escalader immédiatement vers l'équipe d'exploitation et préserver les journaux.",
            "Ne pas exécuter de remédiation automatique sans approbation humaine.",
        ])
    elif payload.severity == "medium":
        recommendations.append("Ouvrir un suivi et vérifier la récurrence du signal.")
    else:
        recommendations.append("Conserver l'événement et surveiller son évolution.")
    if payload.module == "power-cooling":
        recommendations.append("Comparer les mesures aux seuils du fabricant et vérifier les capteurs redondants.")
    return {"engine": "provider-neutral-rule-engine", "provider": None, "mode": "prototype_rules_not_llm",
            "recommendations": recommendations, "human_approval_required": payload.severity in {"high", "critical"},
            "note": "Aucun fournisseur IA externe n'est appelé dans ce prototype."}

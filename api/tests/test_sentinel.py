import os

os.environ.setdefault("SENTINEL_INGESTION_TOKEN", "test-ingestion-secret")
os.environ.setdefault("SENTINEL_READ_TOKEN", "test-read-secret")
os.environ.setdefault("SENTINEL_APPROVAL_TOKEN", "test-approval-secret")

from fastapi.testclient import TestClient
import pytest

from app.main import app
from app import integrations


@pytest.fixture(scope="module")
def client():
    with TestClient(app) as test_client:
        yield test_client


def test_liveness_and_readiness(client):
    live = client.get("/health/live")
    assert live.status_code == 200
    assert live.json()["status"] == "ok"
    ready = client.get("/health/ready")
    assert ready.status_code == 200
    assert ready.json()["checks"] == {"postgres": "ok", "redis": "ok"}


def test_read_and_ingest_tokens_are_separate(client):
    assert client.get("/api/v1/sentinel/modules").status_code == 401
    assert client.get("/api/v1/sentinel/modules", headers={"X-Sentinel-Token": "test-ingestion-secret"}).status_code == 401
    assert client.get("/api/v1/sentinel/modules", headers={"X-Sentinel-Token": "test-read-secret"}).status_code == 200
    payload = {"module": "server-watch", "source": "pytest", "event_type": "test.auth",
               "severity": "info", "message": "auth boundary test"}
    assert client.post("/api/v1/sentinel/events", json=payload,
                       headers={"X-Sentinel-Token": "test-read-secret"}).status_code == 401


def test_event_ingestion_filter_and_overview(client):
    payload = {"module": "server-watch", "source": "pytest", "event_type": "cpu.threshold",
               "severity": "high", "message": "CPU test event", "details": {"cpu_percent": 93.1}}
    created = client.post("/api/v1/sentinel/events", json=payload,
                          headers={"X-Sentinel-Token": "test-ingestion-secret"})
    assert created.status_code == 201
    assert created.json()["accepted"] is True
    read_headers = {"X-Sentinel-Token": "test-read-secret"}
    events = client.get("/api/v1/sentinel/events?module=server-watch&severity=high&limit=10",
                        headers=read_headers)
    assert events.status_code == 200
    assert any(event["message"] == "CPU test event" for event in events.json()["events"])
    overview = client.get("/api/v1/sentinel/overview", headers=read_headers)
    assert overview.status_code == 200
    assert overview.json()["total_events"] >= 1


def test_invalid_module_is_rejected(client):
    payload = {"module": "unknown-module", "source": "pytest", "event_type": "bad.module",
               "severity": "info", "message": "must not be stored"}
    response = client.post("/api/v1/sentinel/events", json=payload,
                           headers={"X-Sentinel-Token": "test-ingestion-secret"})
    assert response.status_code == 422


def test_approval_requires_distinct_human_token_and_never_executes(client):
    payload = {"action": "restart-service", "target": "node-01", "risk": "high",
               "justification": "Service is degraded and restart is proposed.",
               "requested_by": "pytest-agent"}
    created = client.post("/api/v1/sentinel/approvals", json=payload,
                          headers={"X-Sentinel-Token": "test-ingestion-secret"})
    assert created.status_code == 201
    approval_id = created.json()["id"]
    assert created.json()["execution"] == "not_performed"
    wrong = client.post(f"/api/v1/sentinel/approvals/{approval_id}/decision",
                        json={"decision": "approved", "decided_by": "operator"},
                        headers={"X-Sentinel-Token": "test-read-secret"})
    assert wrong.status_code == 401
    decision = client.post(f"/api/v1/sentinel/approvals/{approval_id}/decision",
                           json={"decision": "approved", "decided_by": "human-operator",
                                 "comment": "Approved for controlled maintenance."},
                           headers={"X-Sentinel-Approval-Token": "test-approval-secret"})
    assert decision.status_code == 200
    assert decision.json()["execution"] == "not_performed"
    repeated = client.post(f"/api/v1/sentinel/approvals/{approval_id}/decision",
                           json={"decision": "rejected", "decided_by": "human-operator"},
                           headers={"X-Sentinel-Approval-Token": "test-approval-secret"})
    assert repeated.status_code == 409


def test_rule_engine_is_explicitly_not_an_external_llm(client):
    response = client.post("/api/v1/sentinel/ai/analyze",
                           json={"module": "cyber-defense", "severity": "critical",
                                 "message": "Repeated failed login attempts"},
                           headers={"X-Sentinel-Token": "test-read-secret"})
    assert response.status_code == 200
    assert response.json()["mode"] == "prototype_rules_not_llm"
    assert response.json()["human_approval_required"] is True


def test_prometheus_metrics_endpoint(client):
    response = client.get("/metrics")
    assert response.status_code == 200
    assert "sentinel_events_ingested_total" in response.text


def test_server_metric_adapter_maps_real_prometheus_values(client, monkeypatch):
    async def fake_query(query: str):
        if "node_cpu_seconds_total" in query:
            return [{"value": [0, "12.5"]}]
        if "node_memory_MemAvailable_bytes" in query:
            return [{"value": [0, "61.0"]}]
        if "node_load1" in query:
            return [{"value": [0, "0.42"]}]
        return [{"value": [0, "1"]}]
    monkeypatch.setattr(integrations, "_prom_query", fake_query)
    response = client.get("/api/v1/sentinel/metrics/server",
                          headers={"X-Sentinel-Token": "test-read-secret"})
    assert response.status_code == 200
    assert response.json()["status"] == "available"
    assert response.json()["metrics"]["cpu_percent"] == 12.5


def test_data_guard_reports_unconfigured_backup_honestly(client):
    response = client.get("/api/v1/sentinel/data-guard/status",
                          headers={"X-Sentinel-Token": "test-read-secret"})
    assert response.status_code == 200
    assert response.json()["database"] == "connected"
    assert response.json()["backup"]["verified"] is False


def test_data_guard_verifies_backup_sha256_manifest(client, tmp_path, monkeypatch):
    import hashlib
    import json

    backup_file = tmp_path / "sample.dump"
    backup_file.write_bytes(b"sentinel-test-backup")
    manifest = {"file": backup_file.name, "sha256": hashlib.sha256(backup_file.read_bytes()).hexdigest()}
    manifest_path = tmp_path / "manifest.json"
    manifest_path.write_text(json.dumps(manifest), encoding="utf-8")
    monkeypatch.setenv("BACKUP_MANIFEST_PATH", str(manifest_path))
    response = client.get("/api/v1/sentinel/data-guard/status",
                          headers={"X-Sentinel-Token": "test-read-secret"})
    assert response.status_code == 200
    assert response.json()["backup"]["status"] == "verified"
    assert response.json()["backup"]["verified"] is True


def test_data_guard_detects_backup_checksum_mismatch(client, tmp_path, monkeypatch):
    import json

    backup_file = tmp_path / "tampered.dump"
    backup_file.write_bytes(b"tampered-data")
    manifest_path = tmp_path / "manifest.json"
    manifest_path.write_text(json.dumps({"file": backup_file.name, "sha256": "0" * 64}), encoding="utf-8")
    monkeypatch.setenv("BACKUP_MANIFEST_PATH", str(manifest_path))
    response = client.get("/api/v1/sentinel/data-guard/status",
                          headers={"X-Sentinel-Token": "test-read-secret"})
    assert response.status_code == 200
    assert response.json()["backup"]["status"] == "checksum_mismatch"
    assert response.json()["backup"]["verified"] is False

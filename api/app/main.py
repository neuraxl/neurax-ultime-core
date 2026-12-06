from __future__ import annotations

import json
import os
import secrets
from contextlib import asynccontextmanager
from datetime import datetime, timezone
from typing import Any, Literal
from uuid import uuid4

import httpx
from fastapi import Depends, FastAPI, Header, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field
from pydantic_settings import BaseSettings, SettingsConfigDict
from redis.asyncio import Redis

from .muse_orchestration import arbitrate, create_mission_record, load_model_pool, mission_summary
from sqlalchemy import text
from sqlalchemy.ext.asyncio import create_async_engine


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore", case_sensitive=False)
    database_url: str = "postgresql+psycopg://unx2:unx2_dev_only@postgres:5432/unx2"
    redis_url: str = "redis://redis:6379/0"
    environment: str = "development"
    muse_api_token: str = ""
    muse_cors_origins: str = "http://localhost:3000,http://127.0.0.1:3000"
    muse_memory_ttl_seconds: int = 604800
    ollama_base_url: str = ""
    ollama_model: str = ""
    ai_base_url: str = ""
    ai_model: str = ""
    ai_api_key: str = ""
    ai_provider_name: str = "openai-compatible"
    ai_timeout_seconds: float = 90.0
    muse_arbiter_models: str = ""


settings = Settings()
engine = create_async_engine(settings.database_url, pool_pre_ping=True)
redis_client = Redis.from_url(settings.redis_url, decode_responses=True)


@asynccontextmanager
async def lifespan(_: FastAPI):
    yield
    await engine.dispose()
    await redis_client.aclose()


app = FastAPI(
    title="UNX2 Core API",
    version="0.2.0",
    description="UNX2 core API with the MUSE Omega companion gateway.",
    lifespan=lifespan,
)

allowed_origins = [item.strip() for item in settings.muse_cors_origins.split(",") if item.strip()]
app.add_middleware(
    CORSMiddleware,
    allow_origins=allowed_origins,
    allow_origin_regex=r"chrome-extension://[a-p]{32}",
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT", "DELETE", "OPTIONS"],
    allow_headers=["Authorization", "Content-Type"],
)


async def require_muse_access(authorization: str | None = Header(default=None)) -> None:
    if not settings.muse_api_token:
        if settings.environment.lower() not in {"development", "dev", "local"}:
            raise HTTPException(status_code=503, detail="MUSE_API_TOKEN must be configured outside development.")
        return
    supplied = authorization.removeprefix("Bearer ").strip() if authorization else ""
    if not secrets.compare_digest(supplied, settings.muse_api_token):
        raise HTTPException(status_code=401, detail="Invalid or missing MUSE session token.")


class ChatRequest(BaseModel):
    message: str = Field(min_length=1, max_length=12000)
    conversation_id: str | None = Field(default=None, max_length=100)
    source: str = Field(default="muse-omega", max_length=80)
    provider: Literal["auto", "ollama", "openai-compatible"] = "auto"


class ApprovalRequest(BaseModel):
    action: str = Field(min_length=1, max_length=120)
    description: str = Field(min_length=1, max_length=2000)
    risk: Literal["low", "medium", "high", "critical"] = "medium"
    payload_summary: dict[str, Any] = Field(default_factory=dict)


class ApprovalDecision(BaseModel):
    decision: Literal["approved", "rejected"]
    note: str = Field(default="", max_length=1000)


def configured_provider(preference: str) -> tuple[str, str, str, str]:
    if preference in {"auto", "ollama"} and settings.ollama_base_url and settings.ollama_model:
        return (
            "ollama",
            settings.ollama_base_url.rstrip("/") + "/api/chat",
            settings.ollama_model,
            "",
        )
    if preference in {"auto", "openai-compatible"} and settings.ai_base_url and settings.ai_model:
        return (
            settings.ai_provider_name,
            settings.ai_base_url.rstrip("/") + "/v1/chat/completions",
            settings.ai_model,
            settings.ai_api_key,
        )
    raise HTTPException(
        status_code=503,
        detail="Aucun modèle n'est configuré. Configure Ollama local ou un endpoint cloud compatible OpenAI dans l'environnement UNX2.",
    )


async def ask_model(provider: str, url: str, model: str, api_key: str, messages: list[dict[str, str]]) -> str:
    headers = {"Content-Type": "application/json"}
    if api_key:
        headers["Authorization"] = f"Bearer {api_key}"
    timeout = httpx.Timeout(settings.ai_timeout_seconds, connect=10.0)
    async with httpx.AsyncClient(timeout=timeout) as client:
        if provider == "ollama":
            response = await client.post(
                url,
                json={"model": model, "messages": messages, "stream": False},
                headers=headers,
            )
            response.raise_for_status()
            data = response.json()
            return str(data.get("message", {}).get("content", "")).strip()
        response = await client.post(
            url,
            json={"model": model, "messages": messages, "stream": False},
            headers=headers,
        )
        response.raise_for_status()
        data = response.json()
        return str(data["choices"][0]["message"]["content"]).strip()


async def audit(event: dict[str, Any]) -> None:
    record = {**event, "timestamp": datetime.now(timezone.utc).isoformat()}
    await redis_client.lpush("unx2:muse:audit", json.dumps(record, ensure_ascii=False))
    await redis_client.ltrim("unx2:muse:audit", 0, 499)
    await redis_client.expire("unx2:muse:audit", 60 * 60 * 24 * 30)


@app.get("/health/live", tags=["health"])
async def liveness() -> dict[str, str]:
    return {"status": "ok", "service": "unx2-api"}


@app.get("/health/ready", tags=["health"])
async def readiness() -> dict[str, Any]:
    checks: dict[str, str] = {}
    try:
        async with engine.connect() as connection:
            await connection.execute(text("SELECT 1"))
        checks["postgres"] = "ok"
    except Exception:
        checks["postgres"] = "unavailable"
    try:
        await redis_client.ping()
        checks["redis"] = "ok"
    except Exception:
        checks["redis"] = "unavailable"
    status = "ok" if all(value == "ok" for value in checks.values()) else "degraded"
    if status != "ok":
        raise HTTPException(status_code=503, detail={"status": status, "checks": checks})
    return {"status": status, "checks": checks}


@app.get("/api/v1/modules", tags=["modules"])
async def modules() -> dict[str, Any]:
    return {
        "platform": "UNX2",
        "modules": [
            {"id": "emotion-factory", "name": "EMOTION FACTORY", "status": "foundation"},
            {"id": "muse-omega", "name": "MUSE Ω", "status": "integrated"},
        ],
        "note": "External actions remain disabled until dedicated tools, tenant authorization and approval executors are implemented.",
    }


class AvatarProfile(BaseModel):
    display_name: str = Field(default="MUSE Ω", min_length=1, max_length=60)
    visual_style: str = Field(default="realistic-game", max_length=80)
    body_preset: str = Field(default="custom", max_length=80)
    skin_tone: str = Field(default="medium", max_length=40)
    hair_style: str = Field(default="short", max_length=80)
    outfit: str = Field(default="futuristic-streetwear", max_length=100)
    voice: str = Field(default="fr-neutral", max_length=80)
    accent_color: str = Field(default="#4de8ef", pattern=r"^#[0-9A-Fa-f]{6}$")


@app.get("/api/muse/avatar", tags=["muse"], dependencies=[Depends(require_muse_access)])
async def get_avatar_profile() -> dict[str, Any]:
    raw = await redis_client.get("unx2:muse:avatar:default")
    if raw:
        return json.loads(raw)
    return AvatarProfile().model_dump()


@app.put("/api/muse/avatar", tags=["muse"], dependencies=[Depends(require_muse_access)])
async def save_avatar_profile(profile: AvatarProfile) -> dict[str, Any]:
    data = profile.model_dump()
    await redis_client.set("unx2:muse:avatar:default", json.dumps(data, ensure_ascii=False), ex=60 * 60 * 24 * 365)
    await audit({"type": "avatar_profile_updated", "display_name": profile.display_name})
    return data


@app.get("/api/muse/status", tags=["muse"], dependencies=[Depends(require_muse_access)])
async def muse_status() -> dict[str, Any]:
    local_ready = bool(settings.ollama_base_url and settings.ollama_model)
    cloud_ready = bool(settings.ai_base_url and settings.ai_model)
    return {
        "name": "MUSE Ω",
        "version": "0.3.0",
        "runtime": "hybrid",
        "autonomy": "advanced_supervised",
        "avatar": {"customizable": True, "renderer": "web-client"},
        "providers": {"ollama_local": local_ready, "cloud_openai_compatible": cloud_ready},
        "meta_arbiter": {"configured_models": len(load_model_pool(settings.muse_arbiter_models))},
        "memory": {"backend": "redis", "ttl_seconds": settings.muse_memory_ttl_seconds},
        "approval_gate": True,
        "external_action_execution": False,
        "authentication": "token" if settings.muse_api_token else "development_only",
    }


@app.get("/api/muse/providers", tags=["muse"], dependencies=[Depends(require_muse_access)])
async def muse_providers() -> dict[str, Any]:
    return {
        "providers": [
            {"id": "ollama", "type": "local", "configured": bool(settings.ollama_base_url and settings.ollama_model)},
            {"id": settings.ai_provider_name, "type": "cloud", "configured": bool(settings.ai_base_url and settings.ai_model)},
        ],
        "meta_arbiter_models": len(load_model_pool(settings.muse_arbiter_models)),
        "secrets_stored_server_side": True,
    }


@app.post("/api/muse/chat", tags=["muse"], dependencies=[Depends(require_muse_access)])
async def muse_chat(request: ChatRequest) -> dict[str, Any]:
    conversation_id = request.conversation_id or str(uuid4())
    memory_key = f"unx2:muse:conversation:{conversation_id}"
    raw_history = await redis_client.lrange(memory_key, 0, 17)
    history = [json.loads(item) for item in raw_history]
    system_message = {
        "role": "system",
        "content": (
            "Tu es MUSE Ω, le compagnon numérique de l'écosystème UNX2. "
            "Tu aides à planifier, analyser et préparer des missions. "
            "Tu n'affirmes jamais avoir exécuté une action externe sans preuve. "
            "Tu n'exécutes pas d'achat, d'envoi, de publication, de suppression, "
            "de changement de compte ou d'action irréversible depuis une simple conversation. "
            "Pour ces actions, prépare une demande d'approbation explicite et attends une décision humaine. "
            "Réponds en français sauf demande contraire."
        ),
    }
    messages = [system_message, *history, {"role": "user", "content": request.message}]
    provider = request.provider
    model = "meta-arbiter"
    try:
        if request.provider == "auto":
            context = "\\n".join(f"{item['role']}: {item['content']}" for item in messages)[-20000:]
            deliberation = await run_meta_arbiter(context)
            reply = deliberation["answer"]
            provider = "meta-arbiter"
            model = deliberation["mode"]
        else:
            provider, url, model, api_key = configured_provider(request.provider)
            reply = await ask_model(provider, url, model, api_key, messages)
    except httpx.HTTPError as exc:
        await audit({"type": "model_error", "provider": provider, "conversation_id": conversation_id})
        raise HTTPException(status_code=502, detail=f"Le fournisseur {provider} est injoignable ou a refusé la requête.") from exc
    if not reply:
        raise HTTPException(status_code=502, detail="Le fournisseur IA a retourné une réponse vide.")
    await redis_client.rpush(
        memory_key,
        json.dumps({"role": "user", "content": request.message}, ensure_ascii=False),
        json.dumps({"role": "assistant", "content": reply}, ensure_ascii=False),
    )
    await redis_client.ltrim(memory_key, -18, -1)
    await redis_client.expire(memory_key, settings.muse_memory_ttl_seconds)
    await audit({"type": "chat", "provider": provider, "model": model, "source": request.source, "conversation_id": conversation_id})
    return {
        "reply": reply,
        "conversation_id": conversation_id,
        "provider": provider,
        "model": model,
        "memory": "redis_ttl",
        "autonomy": "advanced_supervised",
    }


@app.delete("/api/muse/conversations/{conversation_id}", tags=["muse"], dependencies=[Depends(require_muse_access)])
async def delete_muse_conversation(conversation_id: str) -> dict[str, str]:
    await redis_client.delete(f"unx2:muse:conversation:{conversation_id}")
    await audit({"type": "conversation_deleted", "conversation_id": conversation_id})
    return {"status": "deleted", "conversation_id": conversation_id}


@app.post("/api/muse/approvals", tags=["muse"], dependencies=[Depends(require_muse_access)])
async def create_approval(request: ApprovalRequest) -> dict[str, Any]:
    approval_id = str(uuid4())
    record = {
        "id": approval_id,
        "action": request.action,
        "description": request.description,
        "risk": request.risk,
        "payload_summary": request.payload_summary,
        "status": "pending",
        "created_at": datetime.now(timezone.utc).isoformat(),
    }
    await redis_client.set(
        f"unx2:muse:approval:{approval_id}",
        json.dumps(record, ensure_ascii=False),
        ex=60 * 60 * 24 * 7,
    )
    await redis_client.lpush("unx2:muse:approvals", approval_id)
    await redis_client.ltrim("unx2:muse:approvals", 0, 99)
    await audit({"type": "approval_requested", "approval_id": approval_id, "action": request.action, "risk": request.risk})
    return {**record, "execution": "not_available_in_sprint_002"}


@app.get("/api/muse/approvals", tags=["muse"], dependencies=[Depends(require_muse_access)])
async def list_approvals() -> dict[str, Any]:
    ids = await redis_client.lrange("unx2:muse:approvals", 0, 49)
    records = await redis_client.mget([f"unx2:muse:approval:{item}" for item in ids]) if ids else []
    return {"approvals": [json.loads(item) for item in records if item]}


@app.post("/api/muse/approvals/{approval_id}/decision", tags=["muse"], dependencies=[Depends(require_muse_access)])
async def decide_approval(approval_id: str, decision: ApprovalDecision) -> dict[str, Any]:
    key = f"unx2:muse:approval:{approval_id}"
    raw = await redis_client.get(key)
    if not raw:
        raise HTTPException(status_code=404, detail="Approval request not found or expired.")
    record = json.loads(raw)
    if record["status"] != "pending":
        raise HTTPException(status_code=409, detail="This approval request already has a decision.")
    record["status"] = decision.decision
    record["decision_note"] = decision.note
    record["decided_at"] = datetime.now(timezone.utc).isoformat()
    await redis_client.set(key, json.dumps(record, ensure_ascii=False), ex=60 * 60 * 24 * 7)
    await audit({"type": "approval_decision", "approval_id": approval_id, "decision": decision.decision})
    return {**record, "execution": "not_available_in_sprint_002"}


class DeliberationRequest(BaseModel):
    prompt: str = Field(min_length=1, max_length=12000)


class MissionStepInput(BaseModel):
    kind: str = Field(default="analyze", max_length=40)
    description: str = Field(min_length=1, max_length=1200)


class MissionCreateRequest(BaseModel):
    goal: str = Field(min_length=1, max_length=3000)
    steps: list[MissionStepInput] = Field(min_length=1, max_length=12)


async def run_meta_arbiter(prompt: str) -> dict[str, Any]:
    pool = load_model_pool(settings.muse_arbiter_models)
    secrets_map = {key: value for key, value in os.environ.items() if key}
    async def fallback(text_prompt: str) -> str:
        provider, url, model, api_key = configured_provider("auto")
        return await ask_model(provider, url, model, api_key, [
            {"role": "system", "content": "Tu es MUSE Ω META-ARBITER. Sois rigoureux, explicite sur les incertitudes et ne prétends jamais avoir exécuté une action."},
            {"role": "user", "content": text_prompt},
        ])
    return await arbitrate(prompt, pool, secrets_map, settings.ai_timeout_seconds, fallback)


@app.post("/api/muse/arbiter/deliberate", tags=["muse"], dependencies=[Depends(require_muse_access)])
async def muse_deliberate(request: DeliberationRequest) -> dict[str, Any]:
    try:
        result = await run_meta_arbiter(request.prompt)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except httpx.HTTPError as exc:
        raise HTTPException(status_code=502, detail="Le META-ARBITER n'a pas pu joindre les modèles configurés.") from exc
    await audit({"type": "meta_arbiter_deliberation", "mode": result.get("mode"), "successful_models": result.get("successful_models", 0)})
    return result


@app.post("/api/muse/missions", tags=["muse"], dependencies=[Depends(require_muse_access)])
async def create_muse_mission(request: MissionCreateRequest) -> dict[str, Any]:
    mission = create_mission_record(request.goal, [item.model_dump() for item in request.steps])
    key = f"unx2:muse:mission:{mission['id']}"
    await redis_client.set(key, json.dumps(mission, ensure_ascii=False), ex=60 * 60 * 24 * 7)
    await redis_client.lpush("unx2:muse:missions", mission["id"])
    await redis_client.ltrim("unx2:muse:missions", 0, 99)
    await audit({"type": "mission_created", "mission_id": mission["id"], "steps": len(mission["steps"])})
    return mission_summary(mission)


@app.get("/api/muse/missions", tags=["muse"], dependencies=[Depends(require_muse_access)])
async def list_muse_missions() -> dict[str, Any]:
    ids = await redis_client.lrange("unx2:muse:missions", 0, 49)
    records = await redis_client.mget([f"unx2:muse:mission:{item}" for item in ids]) if ids else []
    return {"missions": [mission_summary(json.loads(item)) for item in records if item]}


@app.post("/api/muse/missions/{mission_id}/run", tags=["muse"], dependencies=[Depends(require_muse_access)])
async def run_muse_mission(mission_id: str) -> dict[str, Any]:
    key = f"unx2:muse:mission:{mission_id}"
    raw = await redis_client.get(key)
    if not raw:
        raise HTTPException(status_code=404, detail="Mission introuvable ou expirée.")
    mission = json.loads(raw)
    if mission["status"] == "completed":
        raise HTTPException(status_code=409, detail="Cette mission est déjà terminée.")
    mission["status"] = "running"
    for step in mission["steps"]:
        if step["status"] != "queued":
            continue
        if step["kind"] not in {"analyze", "draft", "summarize", "classify", "research_plan"}:
            step["status"] = "awaiting_approval"
            continue
        step["status"] = "running"
        try:
            result = await run_meta_arbiter(
                f"Objectif de mission: {mission['goal']}\nTâche: {step['kind']}\nInstructions: {step['description']}\n"
                "Effectue uniquement le travail intellectuel demandé. N'utilise aucun outil externe et ne prétends pas avoir envoyé, publié, acheté, supprimé ou modifié quoi que ce soit."
            )
            step["result"] = result["answer"]
            step["arbitration"] = {"mode": result["mode"], "successful_models": result.get("successful_models", 0)}
            step["status"] = "completed"
        except Exception as exc:
            step["status"] = "failed"
            step["result"] = f"Échec du traitement IA ({type(exc).__name__})."
            mission["status"] = "paused"
            break
    if mission["status"] != "paused":
        statuses = {step["status"] for step in mission["steps"]}
        mission["status"] = "awaiting_approval" if "awaiting_approval" in statuses else ("approved_not_executed" if "approved_not_executed" in statuses else ("completed" if statuses <= {"completed"} else "paused"))
    mission["updated_at"] = datetime.now(timezone.utc).isoformat()
    await redis_client.set(key, json.dumps(mission, ensure_ascii=False), ex=60 * 60 * 24 * 7)
    await audit({"type": "mission_run", "mission_id": mission_id, "status": mission["status"]})
    return mission_summary(mission)


class MissionDecision(BaseModel):
    decision: Literal["approved", "rejected"]
    note: str = Field(default="", max_length=1000)


@app.post("/api/muse/missions/{mission_id}/steps/{step_id}/decision", tags=["muse"], dependencies=[Depends(require_muse_access)])
async def decide_muse_mission_step(mission_id: str, step_id: str, decision: MissionDecision) -> dict[str, Any]:
    key = f"unx2:muse:mission:{mission_id}"
    raw = await redis_client.get(key)
    if not raw:
        raise HTTPException(status_code=404, detail="Mission introuvable ou expirée.")
    mission = json.loads(raw)
    step = next((item for item in mission["steps"] if item["id"] == step_id), None)
    if not step:
        raise HTTPException(status_code=404, detail="Étape introuvable.")
    if step["status"] != "awaiting_approval":
        raise HTTPException(status_code=409, detail="Cette étape n'attend pas de décision.")
    step["status"] = "approved_not_executed" if decision.decision == "approved" else "rejected"
    step["decision_note"] = decision.note
    step["decided_at"] = datetime.now(timezone.utc).isoformat()
    statuses = {item["status"] for item in mission["steps"]}
    mission["status"] = "paused" if "rejected" in statuses else ("awaiting_approval" if "awaiting_approval" in statuses else ("approved_not_executed" if "approved_not_executed" in statuses else "completed"))
    mission["updated_at"] = datetime.now(timezone.utc).isoformat()
    await redis_client.set(key, json.dumps(mission, ensure_ascii=False), ex=60 * 60 * 24 * 7)
    await audit({"type": "mission_step_decision", "mission_id": mission_id, "step_id": step_id, "decision": decision.decision})
    return mission_summary(mission)

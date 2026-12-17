from contextlib import asynccontextmanager
from typing import Any, Literal

from pydantic import BaseModel, Field

from .pil import prepare_pil_envelope
from .meta_arbiter import MetaArbiter, ProviderUnavailable

from fastapi import FastAPI, HTTPException
from pydantic_settings import BaseSettings, SettingsConfigDict
from redis.asyncio import Redis
from sqlalchemy import text
from sqlalchemy.ext.asyncio import create_async_engine


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")
    database_url: str = "postgresql+psycopg://unx2:unx2_dev_only@postgres:5432/unx2"
    redis_url: str = "redis://redis:6379/0"
    environment: str = "development"
    pil_enabled: bool = True


settings = Settings()
meta_arbiter = MetaArbiter()  # Host registers authenticated provider adapters at startup.
engine = create_async_engine(settings.database_url, pool_pre_ping=True)
redis_client = Redis.from_url(settings.redis_url, decode_responses=True)


@asynccontextmanager
async def lifespan(_: FastAPI):
    yield
    await engine.dispose()
    await redis_client.aclose()


app = FastAPI(
    title="UNX2 Core API",
    version="0.1.0",
    description="Additive API service for UNX2. Existing MQTT broker remains a separate service.",
    lifespan=lifespan,
)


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
        "modules": [{"id": "emotion-factory", "name": "EMOTION FACTORY", "status": "foundation"}],
        "note": "CRM and commercial actions remain disabled until tenant authentication, authorization, audit logging, and migrations are implemented.",
    }



class PILPrepareRequest(BaseModel):
    task: str = Field(min_length=1, max_length=20000)
    mode: Literal["auto", "all", "custom"] = "auto"
    profiles: list[str] = Field(default_factory=list, max_length=5)
    output_format: str = Field(default="structured", max_length=80)


@app.get("/api/v1/pil/status", tags=["pil"])
async def pil_status() -> dict[str, Any]:
    return {
        "module": "PIL_OMEGA",
        "enabled": settings.pil_enabled,
        "profiles": ["phd", "no_ai", "red_team", "artifact", "ooda"],
        "provider_connected": meta_arbiter.status["ready"],
        "meta_arbiter": meta_arbiter.status,
        "execution_status": "provider_ready" if meta_arbiter.status["ready"] else "prompt_composition_only",
    }


@app.post("/api/v1/pil/prepare", tags=["pil"])
async def pil_prepare(request: PILPrepareRequest) -> dict[str, Any]:
    if not settings.pil_enabled:
        raise HTTPException(status_code=503, detail="PIL Omega is disabled by configuration.")
    try:
        return prepare_pil_envelope(
            task=request.task,
            mode=request.mode,
            requested=request.profiles,
            output_format=request.output_format,
        )
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc



@app.post("/api/v1/pil/execute", tags=["pil"])
async def pil_execute(request: PILPrepareRequest) -> dict[str, Any]:
    """Prepare and dispatch a PIL task; returns 503 until a provider adapter is registered."""
    if not settings.pil_enabled:
        raise HTTPException(status_code=503, detail="PIL Omega is disabled by configuration.")
    try:
        envelope = prepare_pil_envelope(
            task=request.task,
            mode=request.mode,
            requested=request.profiles,
            output_format=request.output_format,
        )
        candidates = await meta_arbiter.generate_candidates(
            task=envelope["task"],
            system_instructions=envelope["system_instructions"],
        )
        return {
            "module": envelope["module"],
            "profiles": envelope["profiles"],
            **meta_arbiter.synthesize(candidates),
        }
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except ProviderUnavailable as exc:
        raise HTTPException(
            status_code=503,
            detail={"status": "provider_unavailable", "message": str(exc)},
        ) from exc

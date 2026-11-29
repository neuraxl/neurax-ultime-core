from contextlib import asynccontextmanager
from typing import Any

from fastapi import FastAPI, HTTPException
from fastapi.responses import Response
from pydantic_settings import BaseSettings, SettingsConfigDict
from prometheus_client import CONTENT_TYPE_LATEST, generate_latest
from redis.asyncio import Redis
from sqlalchemy import text
from sqlalchemy.ext.asyncio import create_async_engine

from .integrations import router as integrations_router
from .sentinel import ensure_sentinel_schema, router as sentinel_router


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")
    database_url: str = "postgresql+psycopg://unx2:unx2_dev_only@postgres:5432/unx2"
    redis_url: str = "redis://redis:6379/0"
    environment: str = "development"


settings = Settings()
engine = create_async_engine(settings.database_url, pool_pre_ping=True)
redis_client = Redis.from_url(settings.redis_url, decode_responses=True)


@asynccontextmanager
async def lifespan(app: FastAPI):
    app.state.engine = engine
    app.state.redis = redis_client
    await ensure_sentinel_schema(engine)
    yield
    await engine.dispose()
    await redis_client.aclose()


app = FastAPI(
    title="UNX2 Core API",
    version="0.3.0",
    description="UNX2 core API with LÉVIATHAN SENTINEL Ω monitoring, event ledger and approval foundation.",
    lifespan=lifespan,
)
app.include_router(sentinel_router)
app.include_router(integrations_router)


@app.get("/metrics", include_in_schema=False)
async def prometheus_metrics() -> Response:
    return Response(generate_latest(), media_type=CONTENT_TYPE_LATEST)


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
    health = "ok" if all(value == "ok" for value in checks.values()) else "degraded"
    if health != "ok":
        raise HTTPException(status_code=503, detail={"status": health, "checks": checks})
    return {"status": health, "checks": checks}


@app.get("/api/v1/modules", tags=["modules"])
async def modules() -> dict[str, Any]:
    return {
        "platform": "UNX2",
        "modules": [
            {"id": "emotion-factory", "name": "EMOTION FACTORY", "status": "foundation"},
            {"id": "leviathan-sentinel", "name": "LÉVIATHAN SENTINEL Ω", "status": "prototype"},
        ],
        "note": "External providers and privileged operations remain disabled until authentication, authorization, audit logging, and approval policies are implemented.",
    }

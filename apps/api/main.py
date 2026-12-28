"""Рабочее место и контроль доступа."""

import asyncio
import os
from collections.abc import Callable

import httpx
import psycopg
import redis
from confluent_kafka.admin import AdminClient
from fastapi import FastAPI, Request, Response
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from pydantic import BaseModel

from apps.api.access import router
from apps.api.assistant import router as assistant
from apps.api.documents import router as documents
from apps.api.quality import router as quality
from apps.api.settings import secret as secret
from apps.api.workflow import router as workflow

app = FastAPI(
    title="Полис", description="Проверка локального стенда", version="0.11.0", redoc_url=None
)
app.include_router(router)
app.include_router(documents)
app.include_router(assistant)
app.include_router(quality)
app.include_router(workflow)


@app.exception_handler(psycopg.OperationalError)
@app.exception_handler(redis.RedisError)
async def unavailable(request: Request, exc: Exception) -> JSONResponse:
    return JSONResponse(
        {"detail": "Сервис временно недоступен. Повторите позже."},
        status_code=503,
        headers={"Cache-Control": "no-store"},
    )


@app.exception_handler(RequestValidationError)
async def invalid(request: Request, exc: RequestValidationError) -> JSONResponse:
    return JSONResponse({"detail": "Проверьте формат полей"}, status_code=422)


TOPIC = "polis.events.v1"


def postgres() -> bool:
    with psycopg.connect(
        host="db",
        dbname="polis",
        user="polis_api",
        password=secret("reader"),
        connect_timeout=3,
        options="-c statement_timeout=2000",
    ) as db:
        row = db.execute(
            "SELECT version_num, '[1,2]'::vector <-> '[1,2]'::vector FROM public.alembic_version"
        ).fetchone()
        return row == ("0008", 0.0)


def cache() -> bool:
    with redis.Redis(host="redis", socket_connect_timeout=2, socket_timeout=2) as r:
        return bool(r.ping())


def broker() -> bool:
    client = AdminClient({"bootstrap.servers": "kafka:9092", "socket.timeout.ms": 3000})
    topic = client.list_topics(timeout=3).topics.get(TOPIC)
    return bool(
        topic
        and not topic.error
        and topic.partitions
        and all(p.leader >= 0 for p in topic.partitions.values())
    )


def storage() -> bool:
    return (
        httpx.get("http://minio:9000/minio/health/ready", timeout=3, trust_env=False).status_code
        == 200
    )


def ollama() -> bool:
    r = httpx.get("http://ollama:11434/api/tags", timeout=3, trust_env=False)
    return r.status_code == 200 and isinstance(r.json().get("models"), list)


probes = {
    "PostgreSQL и pgvector": postgres,
    "Redis": cache,
    "Kafka": broker,
    "MinIO": storage,
    "Ollama": ollama,
}
required = {"PostgreSQL и pgvector", "MinIO"}
if os.getenv("POLIS_REQUIRE_REDIS") == "1":
    required.add("Redis")


class Health(BaseModel):
    состояние: str
    сервисы: dict[str, bool]


async def check(fn: Callable[[], bool]) -> bool:
    try:
        return await asyncio.wait_for(asyncio.to_thread(fn), timeout=4)
    except Exception:
        return False


@app.get("/live", summary="Проверка процесса")
def live() -> dict[str, str]:
    return {"состояние": "работает"}


@app.get(
    "/ready",
    summary="Готовность к работе",
    responses={503: {"model": Health, "description": "Основной сервис недоступен"}},
)
async def ready(response: Response) -> Health:
    result = await asyncio.gather(*(check(fn) for fn in probes.values()))
    status = dict(zip(probes, result, strict=True))
    ok = all(status.get(k) for k in required)
    response.status_code = 200 if ok else 503
    return Health(
        состояние=("готов" if all(result) else "ограниченный режим") if ok else "не готов",
        сервисы=status,
    )

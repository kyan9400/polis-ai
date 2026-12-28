"""Экспорт только агрегатов за последние 24 часа во внутренней сети."""

import math
from collections.abc import Iterator
from typing import Any

import psycopg
from fastapi import FastAPI
from fastapi.responses import PlainTextResponse

from apps.api.settings import secret

app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)
LABELS = {
    "reviewed": "Сверено полей OCR",
    "exact": "Совпадения OCR",
    "done": "Успешные обработки",
    "failed": "Ошибки обработки",
    "answers": "Ответы помощника",
    "cited": "Ответы с источниками",
    "rated": "Оценённые ответы",
    "positive": "Полезные ответы",
    "ocr_p50": "Медиана времени обработки",
    "ocr_p95": "95-й процентиль времени обработки",
    "answer_p95": "95-й процентиль времени ответа",
}


def lines(data: dict[str, Any]) -> Iterator[str]:
    for key, label in LABELS.items():
        name = "polis_" + key + "_24h" + ("_seconds" if "_p" in key else "")
        value = data[key]
        if value is None:
            continue
        if not isinstance(value, (int, float)) or not math.isfinite(value) or value < 0:
            raise ValueError("Недопустимое значение")
        yield f"# HELP {name} {label} за сутки"
        yield f"# TYPE {name} gauge"
        yield f"{name} {value}"


@app.get("/metrics")
def metrics() -> PlainTextResponse:
    with psycopg.connect(
        host="db",
        dbname="polis",
        user="polis_metrics",
        password=secret("metrics"),
        connect_timeout=4,
        options="-c statement_timeout=5000",
    ) as db:
        row = db.execute("SELECT polis.monitoring_day()").fetchone()
        assert row
        return PlainTextResponse(
            "\n".join(lines(row[0])) + "\n", media_type="text/plain; version=0.0.4; charset=utf-8"
        )

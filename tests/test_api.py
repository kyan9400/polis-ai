"""Проверка поведения при частичной недоступности стенда."""

import pytest
from fastapi.testclient import TestClient

from apps.api import main

client = TestClient(main.app)


def test_live():
    assert client.get("/live").json() == {"состояние": "работает"}
    assert set(client.get("/openapi.json").json()["paths"]) >= {
        "/live",
        "/ready",
        "/api/v1/auth/login",
        "/api/v1/claims",
    }


@pytest.mark.parametrize(
    ("failed", "code", "state"),
    [
        (None, 200, "готов"),
        ("Redis", 200, "ограниченный режим"),
        ("Kafka", 200, "ограниченный режим"),
        ("Ollama", 200, "ограниченный режим"),
        ("MinIO", 503, "не готов"),
        ("PostgreSQL и pgvector", 503, "не готов"),
    ],
)
def test_ready(monkeypatch, failed, code, state):
    def broken():
        raise ConnectionError("секрет")

    for key in main.probes:
        monkeypatch.setitem(main.probes, key, broken if key == failed else lambda: True)
    response = client.get("/ready")
    assert response.status_code == code
    assert response.json() == {"состояние": state, "сервисы": {k: k != failed for k in main.probes}}
    assert client.get("/live").status_code == 200

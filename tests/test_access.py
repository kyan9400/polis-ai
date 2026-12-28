"""Проверка формата JWT и формы входа без доступа к базе."""

from datetime import UTC, datetime, timedelta
from uuid import uuid4

import jwt
import pytest
from fastapi.testclient import TestClient

from apps.api import access, main


def test_session(monkeypatch):
    monkeypatch.setattr(access, "secret", lambda _: "x" * 64)
    uid, sid = uuid4(), uuid4()
    now = datetime.now(UTC)
    token = access.issue(uid, sid, now)
    assert access.decode(token) == (uid, sid)
    with pytest.raises(jwt.ExpiredSignatureError):
        access.decode(access.issue(uid, sid, now - timedelta(hours=1)))
    monkeypatch.setattr(access, "secret", lambda _: "y" * 64)
    with pytest.raises(jwt.InvalidTokenError):
        access.decode(token)


def test_form():
    client = TestClient(main.app)
    assert client.post("/api/v1/auth/login", json={}).status_code == 403
    main.app.dependency_overrides[access.connect] = lambda: None
    try:
        r = client.post(
            "/api/v1/auth/login",
            json={"login": "test", "password": "приватно", "role": "admin"},
            headers={"X-Polis": "1"},
        )
        assert r.status_code == 422
        assert "приватно" not in r.text
    finally:
        main.app.dependency_overrides.clear()

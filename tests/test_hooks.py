"""Проверка доставки без вызова сторонних систем."""

import hmac
from uuid import uuid4

import httpx
import pytest

from apps.hooks import outcome, route, send


def test_signature(monkeypatch):
    eid = uuid4()
    body = b'{"version":1}'
    key = "k" * 64
    monkeypatch.setattr("apps.hooks.time.time", lambda: 1700000000)
    requests = []

    def receiver(req):
        requests.append(req)
        assert req.headers["Idempotency-Key"] == str(eid)
        assert req.headers["X-Polis-Timestamp"] == "1700000000"
        assert req.content == body
        assert (
            req.headers["X-Polis-Signature"]
            == "sha256=" + hmac.digest(key.encode(), b"1700000000." + body, "sha256").hex()
        )
        return httpx.Response(307, headers={"Location": "https://other.invalid"})

    with httpx.Client(transport=httpx.MockTransport(receiver)) as client:
        assert send(client, "https://example.invalid", key, body, eid) == 307
    assert len(requests) == 1


@pytest.mark.parametrize(
    "code,attempt,result",
    [
        (204, 1, ("sent", 0)),
        (503, 4, ("pending", 900)),
        (500, 5, ("dead", 0)),
        (401, 1, ("dead", 0)),
        (429, 1, ("pending", 15)),
        (0, 2, ("pending", 60)),
        (302, 1, ("dead", 0)),
    ],
)
def test_retry(code, attempt, result):
    assert outcome(code, attempt) == result


@pytest.mark.parametrize(
    "url",
    [
        "http://example.invalid",
        "https://u:p@example.invalid/",
        "https://example.invalid/?p=1",
        "https://example.invalid/#f",
    ],
)
def test_invalid_destination(url, monkeypatch):
    monkeypatch.setenv("POLIS_HOOK_URL", url)
    with pytest.raises(ValueError):
        route()


def test_explicit_start(monkeypatch):
    monkeypatch.setenv("POLIS_HOOK_URL", "https://example.invalid/events")
    monkeypatch.setenv("POLIS_HOOK_DEPARTMENT", str(uuid4()))
    monkeypatch.setenv("POLIS_HOOK_FROM", "2026-01-01")
    with pytest.raises(ValueError):
        route()
    monkeypatch.setenv("POLIS_HOOK_FROM", "2026-01-01T12:00:00+03:00")
    assert route().since.utcoffset().total_seconds() == 10800

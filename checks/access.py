"""Сквозной тест на двух учебных отделах. Запускать только на стенде."""

import json
import os
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

import httpx


def run() -> None:
    accounts = json.loads(Path(".secrets/accounts.json").read_text())
    url = "http://127.0.0.1:" + os.getenv("POLIS_PORT", "8113") + "/api/v1/"

    @contextmanager
    def client(name: str) -> Iterator[httpx.Client]:
        c = httpx.Client(base_url=url, headers={"X-Polis": "1"}, timeout=30, trust_env=False)
        r = c.post("auth/login", json={"login": name, "password": accounts[name]})
        assert r.status_code == 200, (name, r.status_code)
        assert "HttpOnly" in r.headers["set-cookie"]
        try:
            yield c
        finally:
            c.close()

    assert httpx.get(url + "claims", timeout=30, trust_env=False).status_code == 401
    with client("operator") as op, client("operator2") as north:
        assert op.get("claims/ДТП-017").status_code == 200
        assert north.get("claims/ДТП-017").status_code == 404
        assert op.get("claims/ДТП-101").status_code == 404
        assert north.get("claims/ДТП-101").status_code == 200
        assert op.get("members").status_code == 403
        assert op.get("security").status_code == 403
        assert (
            op.patch("claims/ДТП-017", json={"revision": 1, "action": "ready"}).status_code == 403
        )
        token = op.cookies["polis_sid"]
        assert op.post("auth/logout").status_code == 200
        assert op.get("auth/me", headers={"Cookie": "polis_sid=" + token}).status_code == 401
    print("Изоляция отделов, запрет правки и отзыв сессии проверены.")
    with client("specialist") as sp, client("expert") as ex, client("lead") as lead:
        assert sp.get("claims/ДТП-017").status_code == 200
        assert sp.get("claims/ДТП-002").status_code == 404
        assert ex.get("claims/ДТП-005").status_code == 200
        assert ex.get("claims/ДТП-017").status_code == 404
        assert lead.get("claims/ДТП-002").status_code == 200
    print("Назначения специалиста, эксперта и доступ руководителя проверены.")
    with client("admin") as admin, client("auditor") as auditor, client("engineer") as engineer:
        for actor in (admin, auditor, engineer):
            assert actor.get("claims").status_code == 403
        assert engineer.get("security").status_code == 403
        assert auditor.get("members").status_code == 403
        events = auditor.get("security").json()
        assert any(e["action"] == "Выход" for e in events)
        assert all(e["login"] != "operator2" for e in events)
        assert not any(v in str(events) for v in accounts.values())
        own = admin.get("members").json()
        member = next(m for m in own if m["login"] == "engineer")
        path = "members/" + member["id"]
        assert auditor.patch(path, json={"active": False, "role": "engineer"}).status_code == 403
        with client("admin2") as other:
            assert other.patch(path, json={"active": False, "role": "engineer"}).status_code == 404
        if os.getenv("POLIS_TEST_REVOKE") == "1":
            try:
                assert (
                    admin.patch(path, json={"active": False, "role": "engineer"}).status_code == 200
                )
                assert engineer.get("auth/me").status_code == 401
            finally:
                assert (
                    admin.patch(path, json={"active": True, "role": "engineer"}).status_code == 200
                )
            assert engineer.get("auth/me").status_code == 401
            print("Отзыв и повторное включение без оживления старой сессии проверены.")
    print("Семь ролей и область журнала проверены.")


if __name__ == "__main__":
    run()

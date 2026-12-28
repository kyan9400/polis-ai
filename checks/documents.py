"""Сквозная проверка с одним новым вымышленным делом в учебной базе."""

import io
import json
import os
import time
from pathlib import Path
from uuid import uuid4

import httpx
from PIL import Image
from pypdf import PdfWriter

URL = "http://127.0.0.1:" + os.getenv("POLIS_PORT", "8113") + "/api/v1/"
ACCOUNTS = json.loads(Path(".secrets/accounts.json").read_text())


def login(name: str) -> httpx.Client:
    client = httpx.Client(base_url=URL, headers={"X-Polis": "1"}, timeout=120, trust_env=False)
    client.post("auth/login", json={"login": name, "password": ACCOUNTS[name]}).raise_for_status()
    return client


def image(color: str, fmt: str = "PNG") -> bytes:
    buf = io.BytesIO()
    Image.new("RGB", (150, 100), color).save(buf, format=fmt)
    return buf.getvalue()


def run() -> None:
    op = login("operator")
    sp = login("specialist")
    other = login("operator2")
    next_user = login("second")
    people = {u["login"]: u["id"] for u in op.get("specialists").raise_for_status().json()}
    key = {"Idempotency-Key": str(uuid4())}
    body = {"specialist": people["specialist"], "time": "17:00", "name": "Учебная Проверка"}
    first = op.post("claims", json=body, headers=key).raise_for_status().json()
    assert first == op.post("claims", json=body, headers=key).raise_for_status().json()
    assert op.post("claims", json={**body, "time": "18:00"}, headers=key).status_code == 409
    base = "claims/" + first["id"]
    path = base + "/documents"
    assert len(op.get(path).raise_for_status().json()["missing"]) == 3
    assert other.get(path).status_code == 404
    print("Регистрация, повтор и изоляция отдела проверены.", flush=True)
    red = image("red")

    def put(kind: str, data: bytes, rev: int, mime: str = "image/png") -> httpx.Response:
        return op.put(f"{path}/{kind}?revision={rev}", content=data, headers={"Content-Type": mime})

    assert put("application", b"invalid", 1).status_code == 422
    r = put("application", red, 1)
    if r.status_code == 202:
        assert len(op.get(path).json()["missing"]) == 3
        assert op.get(path + "/application/1").status_code == 404
        print("Карантин закрыт для скачивания. Ожидается запуск ClamAV.", flush=True)
        for _ in range(24):
            time.sleep(20)
            r = put("application", red, 1)
            if r.status_code != 202:
                break
    assert r.status_code == 201, (r.status_code, r.text)
    assert put("policy", red, 1).json()["duplicate"]
    assert put("application", image("blue"), 1).status_code == 409
    assert put("application", image("blue"), 2).json()["seq"] == 2
    assert put("policy", image("green", "JPEG"), 3, "image/jpeg").status_code == 201
    writer = PdfWriter()
    writer.add_blank_page(100, 100)
    buf = io.BytesIO()
    writer.write(buf)
    assert put("damage", buf.getvalue(), 4, "application/pdf").status_code == 201
    assert op.get(path).json()["missing"] == []
    assert sp.get(path + "/application/1").content == red
    assert sp.get(path + "/application/2").content == image("blue")
    assert other.get(path + "/application/1").status_code == 404
    print("Все три формата, повтор, архивная версия и комплект проверены.", flush=True)
    change = {"specialist": people["second"], "revision": 5}
    assert sp.patch(base + "/assignment", json=change).status_code == 403
    assert op.patch(base + "/assignment", json=change).status_code == 200
    assert sp.get(path + "/application/1").status_code == 404
    assert next_user.get(path + "/application/1").content == red
    for client in (op, sp, other, next_user):
        client.post("auth/logout").raise_for_status()
        client.close()
    print("Переназначение и немедленный отзыв доступа проверены.", flush=True)


if __name__ == "__main__":
    run()

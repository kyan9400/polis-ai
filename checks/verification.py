"""Запуск только на учебном стенде после checks.recognition."""

import time
from contextlib import closing

import httpx

from apps.verification import Row
from checks.documents import login


def wait(client: httpx.Client, path: str) -> Row:
    for _ in range(45):
        result = client.get(path).raise_for_status().json()
        if result.get("verification"):
            return dict(result)
        time.sleep(2)
    raise RuntimeError("Обработчик не вернул результат сверки")


def run() -> None:
    with (
        closing(login("second")) as expert,
        closing(login("operator")) as operator,
        closing(login("specialist")) as previous,
    ):
        case = next(
            x
            for x in reversed(expert.get("claims").raise_for_status().json())
            if x["name"] == "Учебная Сверка" and x["assigned"] == "second" and x["docs"] == 1
        )
        path = "claims/" + case["id"]
        before = wait(expert, path + "/documents")
        issues = before["verification"]["issues"]
        assert any(i["code"] == "missing.policy" for i in issues)
        target = next(f for f in before["versions"][0]["fields"] if f["name"] == "event_date")
        endpoint = path + "/fields/" + target["id"]
        body = dict(
            value="15.12.2026",
            reason="Дата сверена со страницей заявления",
            revision=before["revision"],
        )
        assert operator.patch(endpoint, json=body).status_code == 403
        assert previous.patch(endpoint, json=body).status_code == 404
        assert expert.patch(endpoint, json={**body, "reason": "   "}).status_code == 422
        assert expert.patch(endpoint, json={**body, "value": "31.02.2026"}).status_code == 422
        expert.patch(endpoint, json=body).raise_for_status()
        assert expert.patch(endpoint, json=body).status_code == 409
        after = wait(expert, path + "/documents")
        assert after["revision"] == before["revision"] + 1
        assert not any(
            i["code"] == "review." + target["id"] for i in after["verification"]["issues"]
        )
        record = next(f for f in after["versions"][0]["fields"] if f["id"] == target["id"])
        assert record["value"] == target["value"]
        assert record["reviews"][0]["author"] == "second"
        assert record["reviews"][0]["reason"] == body["reason"]
        for client in (expert, operator, previous):
            client.post("auth/logout").raise_for_status()
        print("Права, версия, обоснование, история и повторная сверка проверены.")


if __name__ == "__main__":
    run()

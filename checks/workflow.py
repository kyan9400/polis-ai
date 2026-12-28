"""Сквозная проверка API, Kafka и смены прав на вымышленном деле."""

import time
from contextlib import ExitStack, closing
from uuid import uuid4

from checks.documents import login


def run() -> None:
    with ExitStack() as stack:
        op, sp, other, second, admin = [
            stack.enter_context(closing(login(name)))
            for name in ("operator", "specialist", "operator2", "second", "admin")
        ]
        for client in (op, sp, other, second, admin):
            client.headers["Connection"] = "close"
        people = {p["login"]: p["id"] for p in op.get("specialists").raise_for_status().json()}
        body = dict(name="Учебный обмен", specialist=people["specialist"], time="15:30")
        headers = {"Idempotency-Key": str(uuid4())}
        claim = op.post("claims", json=body, headers=headers).raise_for_status().json()
        assert claim == op.post("claims", json=body, headers=headers).raise_for_status().json()
        base = "claims/" + claim["id"]
        assert other.get(base + "/events").status_code == 404
        assert sp.get("integrations/deliveries").status_code == 403
        assert admin.get("integrations/deliveries").status_code == 200
        assert admin.post("integrations/deliveries/" + str(uuid4()) + "/retry").status_code == 404
        page = op.get(base + "/events?limit=1").raise_for_status().json()
        event = page["items"][0]
        assert event["topic"] == "claim.created" and "name" not in event
        print("Регистрация и права проверены", flush=True)
        for _ in range(60):
            items = sp.get("notifications?unread=true").raise_for_status().json()["items"]
            found = [n for n in items if n["id"] == event["id"]]
            if found:
                break
            time.sleep(2)
        assert len(found) == 1 and found[0]["number"] == claim["id"]
        mark = "notifications/" + event["id"] + "/read"
        assert other.put(mark).status_code == 404
        first = sp.put(mark).raise_for_status().json()
        assert first == sp.put(mark).raise_for_status().json()
        op.patch(
            base + "/assignment", json={"specialist": people["second"], "revision": 1}
        ).raise_for_status()
        assert sp.put(mark).status_code == 404 and sp.get(base + "/events").status_code == 404
        entries = (
            second.get(base + "/events", params={"after": page["after"]})
            .raise_for_status()
            .json()["items"]
        )
        assert any(e["topic"] == "claim.assigned" and e["revision"] == 2 for e in entries)
        for client in (op, sp, other, second, admin):
            client.post("auth/logout").raise_for_status()
        print("Kafka, личное уведомление, повторное чтение и отзыв доступа проверены")


if __name__ == "__main__":
    run()

"""Доставка с настоящей очередью и изолированным получателем. Все изменения откатываются."""

from datetime import UTC, datetime
from uuid import uuid4

import httpx
import psycopg
from psycopg.rows import dict_row

from apps.api.settings import secret
from apps.hooks import Route, deliver


def run() -> None:
    dep, uid, cid, eid = uuid4(), uuid4(), uuid4(), uuid4()
    route = Route(dep, "https://receiver.invalid/hook", datetime(2020, 1, 1, tzinfo=UTC))
    received = []

    def endpoint(request: httpx.Request) -> httpx.Response:
        assert request.headers["Idempotency-Key"] == str(eid)
        assert request.headers["X-Polis-Signature"].startswith("sha256=")
        received.append(request.content)
        return httpx.Response((503, 403, 204)[len(received) - 1])

    with (
        psycopg.connect(
            host="db",
            dbname="polis",
            user="postgres",
            password=secret("admin"),
            row_factory=dict_row,
        ) as db,
        db.transaction(force_rollback=True),
        httpx.Client(transport=httpx.MockTransport(endpoint)) as client,
    ):
        db.execute("SET LOCAL search_path=polis,public")
        db.execute("INSERT INTO departments(id,name) VALUES(%s,%s)", (dep, str(dep)))
        db.execute("INSERT INTO users(id,subject) VALUES(%s,%s)", (uid, str(uid)))
        db.execute("INSERT INTO memberships VALUES(%s,%s,'admin',true)", (dep, uid))
        db.execute(
            "INSERT INTO claims(id,department_id,assigned_to,due_at) VALUES(%s,%s,%s,now())",
            (cid, dep, uid),
        )
        db.execute(
            """INSERT INTO outbox(id,claim_id,revision,topic,trace_id)
        VALUES(%s,%s,1,'claim.created',gen_random_uuid())""",
            (eid, cid),
        )
        db.execute("SET LOCAL ROLE polis_relay")
        for expected in [True, False]:
            result = db.execute(
                "SELECT accept_event(%s,%s,%s) AS fresh", (eid, dep, route.destination)
            ).fetchone()
            assert result and result["fresh"] is expected
        assert deliver(db, client, route, "k" * 64)
        state = db.execute(
            "SELECT state,attempts,last_code,next_at>now() AS delayed FROM deliveries WHERE event_id=%s",
            (eid,),
        ).fetchone()
        assert state == dict(state="pending", attempts=1, last_code=503, delayed=True)
        assert not deliver(db, client, route, "k" * 64)
        db.execute("UPDATE deliveries SET next_at=now() WHERE event_id=%s", (eid,))
        assert deliver(db, client, route, "k" * 64)
        db.execute("SET LOCAL ROLE polis_web")
        db.execute(
            "SELECT set_config('polis.actor',%s,true),set_config('polis.department',%s,true)",
            (str(uid), str(uuid4())),
        )
        assert not db.execute(
            "SELECT event_id FROM deliveries WHERE event_id=%s", (eid,)
        ).fetchone()
        db.execute("SELECT set_config('polis.department',%s,true)", (str(dep),))
        assert db.execute(
            """UPDATE deliveries SET state='pending',attempts=0,next_at=now(),last_code=NULL
        WHERE event_id=%s AND state='dead' RETURNING event_id""",
            (eid,),
        ).fetchone()
        db.execute("SET LOCAL ROLE polis_relay")
        assert deliver(db, client, route, "k" * 64)
        assert not deliver(db, client, route, "k" * 64)
        assert db.execute("SELECT state FROM deliveries WHERE event_id=%s", (eid,)).fetchone() == {
            "state": "sent"
        }
        assert len(received) == 3 and len(set(received)) == 1
    print("Дубликат, отложенная доставка, остановка, изоляция и ручной повтор проверены.")


if __name__ == "__main__":
    run()

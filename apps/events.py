"""Доставка с подтверждением Kafka и атомарной регистрацией входящих событий."""

import json
import logging
import time
from datetime import UTC, datetime
from typing import Any
from uuid import UUID

import psycopg
from confluent_kafka import Consumer, Producer
from psycopg.rows import dict_row

from apps.api.settings import secret

TOPIC = "polis.events.v1"
GROUP = "workflow-v1"
Row = dict[str, Any]
DB = psycopg.Connection[Row]


def connect() -> DB:
    return psycopg.connect(
        host="db",
        dbname="polis",
        user="polis_relay",
        password=secret("relay"),
        row_factory=dict_row,
        autocommit=True,
        connect_timeout=12,
        options="-c search_path=polis,public -c statement_timeout=10000 -c idle_in_transaction_session_timeout=45000",
    )


def envelope(row: Row) -> dict[str, Any]:
    return dict(
        id=str(row["id"]),
        version=1,
        claim_id=str(row["claim_id"]),
        topic=row["topic"],
        revision=row["revision"],
        trace_id=str(row["trace_id"]),
        created_at=row["created_at"].astimezone(UTC).isoformat(),
    )


def payload(row: Row) -> bytes:
    return json.dumps(envelope(row), sort_keys=True, separators=(",", ":")).encode()


def publish_one(db: DB, producer: Producer) -> bool:
    with db.transaction():
        row = db.execute("""SELECT e.* FROM outbox e WHERE sent_at IS NULL
          AND NOT EXISTS(SELECT FROM outbox p WHERE p.claim_id=e.claim_id AND p.sent_at IS NULL
          AND (p.revision,p.position)<(e.revision,e.position))
          ORDER BY e.position LIMIT 1 FOR UPDATE OF e SKIP LOCKED""").fetchone()
        if not row:
            return False
        received = []

        def delivered(error: Any, message: Any) -> None:
            received.append(error is None)

        producer.produce(
            TOPIC, key=str(row["claim_id"]).encode(), value=payload(row), on_delivery=delivered
        )
        if producer.flush(20) or received != [True]:
            raise RuntimeError("Нет подтверждения брокера")
        db.execute("UPDATE outbox SET sent_at=clock_timestamp() WHERE id=%s", (row["id"],))
        return True


def publish() -> None:
    producer = Producer(
        {
            "bootstrap.servers": "kafka:9092",
            "enable.idempotence": True,
            "acks": "all",
            "message.timeout.ms": 15000,
        }
    )
    with connect() as db:
        while True:
            if not publish_one(db, producer):
                time.sleep(1)


def parse_id(raw: bytes | None) -> UUID | None:
    if not raw or len(raw) > 2048:
        return None
    try:
        return UUID(str(json.loads(raw)["id"]))
    except (ValueError, TypeError, KeyError, RecursionError):
        return None


def accept(
    db: DB,
    message: Any,
    department: UUID | None,
    destination: str | None,
    since: datetime | None = None,
) -> None:
    raw = message.value()
    eid = parse_id(raw)
    with db.transaction():
        row = db.execute("SELECT * FROM outbox WHERE id=%s", (eid,)).fetchone() if eid else None
        if not row or message.key() != str(row["claim_id"]).encode() or raw != payload(row):
            db.execute(
                """INSERT INTO rejected_events(part,offset_id,reason)
                VALUES(%s,%s,'Нет совпадения с журналом') ON CONFLICT DO NOTHING""",
                (message.partition(), message.offset()),
            )
            return
        if since is None or row["created_at"] < since:
            destination = None
        db.execute("SELECT accept_event(%s,%s,%s)", (eid, department, destination))


def consume(
    department: UUID | None, destination: str | None, since: datetime | None = None
) -> None:
    client = Consumer(
        {
            "bootstrap.servers": "kafka:9092",
            "group.id": GROUP,
            "enable.auto.commit": False,
            "enable.auto.offset.store": False,
            "auto.offset.reset": "earliest",
        }
    )
    try:
        client.subscribe([TOPIC])
        with connect() as db:
            while True:
                message = client.poll(1)
                if message is None:
                    continue
                if message.error():
                    raise RuntimeError("Ошибка чтения Kafka")
                accept(db, message, department, destination, since)
                result = client.commit(message=message, asynchronous=False)
                if not result or any(p.error for p in result):
                    raise RuntimeError("Ошибка подтверждения позиции Kafka")
    finally:
        client.close()


def supervise(run: Any) -> None:
    while True:
        try:
            run()
        except Exception as exc:
            logging.error("Доставка прервана (%s). Повтор через 5 секунд", type(exc).__name__)
            time.sleep(5)

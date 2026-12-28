"""Проверки обмена данными внутри изолированного стенда разработки."""

import io
import json
import time
from pathlib import Path
from uuid import uuid4

import httpx
import psycopg
import redis
from confluent_kafka import Consumer, Producer, TopicPartition

from apps.api.main import secret
from database.bootstrap import BUCKET, PROBE_TOPIC, objects


def run() -> None:
    response = httpx.get("http://api:8000/ready", timeout=10)
    response.raise_for_status()
    assert all(response.json()["сервисы"].values()), response.text
    with psycopg.connect(
        host="db", dbname="polis", user="polis_api", password=secret("reader")
    ) as conn:
        assert conn.execute("select version_num from alembic_version").fetchone() == ("0007",)
        assert conn.execute("select has_schema_privilege('polis','USAGE')").fetchone() == (False,)
    token = str(uuid4())
    r = redis.Redis(host="redis", socket_timeout=5)
    assert r.set(token, "1", nx=True, ex=60) and 0 < r.ttl(token) <= 60
    assert r.get(token) == b"1"
    r.delete(token)
    print("Готовность API, ограничения роли и Redis проверены.")
    obj = objects()
    versions = []
    try:
        for body in (b"first", b"second"):
            version = obj.put_object(BUCKET, token, io.BytesIO(body), len(body)).version_id
            assert version
            versions.append(version)
        assert versions[0] != versions[1]
        stream = obj.get_object(BUCKET, token, version_id=versions[0])
        try:
            assert stream.read() == b"first"
        finally:
            stream.close()
            stream.release_conn()
    finally:
        for version in versions:
            obj.remove_object(BUCKET, token, version_id=version)
    print("MinIO вернул исходную версию объекта.")
    config = {"bootstrap.servers": "kafka:9092"}
    consumer = Consumer({**config, "group.id": "probe-" + token, "enable.auto.commit": False})
    producer = Producer(config)
    try:
        partition = TopicPartition(PROBE_TOPIC, 0)
        end = consumer.get_watermark_offsets(partition, timeout=15)[1]
        consumer.assign([TopicPartition(PROBE_TOPIC, 0, end)])
        event = json.loads(Path("contracts/event.example.json").read_text())
        event["id"] = token
        producer.produce(PROBE_TOPIC, key=event["claim_id"], value=json.dumps(event), partition=0)
        assert producer.flush(15) == 0
        until = time.monotonic() + 25
        while time.monotonic() < until:
            msg = consumer.poll(1)
            if msg is not None and not msg.error() and json.loads(msg.value() or b"null") == event:
                break
        else:
            raise RuntimeError("Тестовое событие не получено")
    finally:
        consumer.close()
    print("Kafka вернула отправленное событие. Учебный стенд готов.")


if __name__ == "__main__":
    run()

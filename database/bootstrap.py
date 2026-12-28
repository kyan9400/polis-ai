"""Повторяемая подготовка локального стенда."""

import time
from collections.abc import Callable

import psycopg
from alembic import command
from alembic.config import Config
from confluent_kafka.admin import AdminClient, NewTopic  # type: ignore[attr-defined]
from minio import Minio
from minio.commonconfig import ENABLED
from minio.versioningconfig import VersioningConfig
from psycopg import sql

from apps.api.main import TOPIC, broker, secret, storage
from database.seed import prepare
from database.storage import provision

PROBE_TOPIC = "polis.probe.v1"
BUCKET = "polis-documents"


def objects() -> Minio:
    return Minio(
        "minio:9000", access_key="polisstorage", secret_key=secret("storage"), secure=False
    )


def wait(probe: Callable[[], bool], name: str) -> None:
    for _ in range(40):
        try:
            if probe():
                return
        except Exception:
            pass
        time.sleep(2)
    raise RuntimeError(f"Сервис недоступен: {name}")


def prepare_documents() -> None:
    command.upgrade(Config("alembic.ini"), "head")
    with psycopg.connect(
        host="db", dbname="polis", user="postgres", password=secret("admin")
    ) as db:
        db.execute("SELECT pg_advisory_xact_lock(930031)")
        if not db.execute("SELECT 1 FROM pg_roles WHERE rolname='polis_api'").fetchone():
            db.execute("CREATE ROLE polis_api LOGIN")
        db.execute(
            sql.SQL("ALTER ROLE polis_api PASSWORD {}").format(sql.Literal(secret("reader")))
        )
        try:
            metrics_key = secret("metrics")
        except FileNotFoundError:
            metrics_key = None
        if metrics_key:
            if not db.execute("SELECT FROM pg_roles WHERE rolname='polis_metrics'").fetchone():
                db.execute("CREATE ROLE polis_metrics LOGIN NOSUPERUSER NOBYPASSRLS")
            db.execute(
                sql.SQL("ALTER ROLE polis_metrics PASSWORD {}").format(sql.Literal(metrics_key))
            )
            db.execute("GRANT USAGE ON SCHEMA polis TO polis_metrics")
            db.execute("GRANT EXECUTE ON FUNCTION polis.monitoring_day() TO polis_metrics")
        db.execute("GRANT SELECT ON public.alembic_version TO polis_api")
        db.execute(sql.SQL("ALTER ROLE polis_ocr PASSWORD {}").format(sql.Literal(secret("ocr"))))
        db.execute(
            sql.SQL("ALTER ROLE polis_relay PASSWORD {}").format(sql.Literal(secret("relay")))
        )
        prepare(db)
    print("Схема и роль проверки готовы.")
    wait(storage, "MinIO")
    client = objects()
    if not client.bucket_exists(BUCKET):
        client.make_bucket(BUCKET)
    client.set_bucket_versioning(BUCKET, VersioningConfig(ENABLED))
    provision(client)
    print("Хранилище с версиями готово.")


def bootstrap() -> None:
    prepare_documents()
    admin = AdminClient({"bootstrap.servers": "kafka:9092"})
    existing = admin.list_topics(timeout=20).topics
    for topic in (TOPIC, PROBE_TOPIC):
        if topic not in existing:
            admin.create_topics(
                [NewTopic(topic, num_partitions=3, replication_factor=1)], request_timeout=25
            )[topic].result(30)
    wait(broker, "Kafka")
    print("Тема Kafka готова.")


if __name__ == "__main__":
    bootstrap()

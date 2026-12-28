"""Согласованный снимок PostgreSQL и версий объектов. Восстановление только в пустой контур."""

import hashlib
import io
import os
import re
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Any

import psycopg
from minio import Minio
from minio.commonconfig import ENABLED
from minio.versioningconfig import VersioningConfig
from psycopg import sql

from apps.api.settings import secret

BUCKETS = {"versions": "polis-documents", "quarantine": "polis-quarantine"}
ROLES = ("polis_web", "polis_ocr", "polis_api", "polis_relay", "polis_metrics")


def restic(*args: str) -> None:
    env = dict(
        os.environ, RESTIC_PASSWORD_FILE="/run/secrets/restic", RESTIC_CACHE_DIR="/tmp/cache"
    )
    if os.environ["RESTIC_REPOSITORY"].startswith("s3:"):
        env.update(AWS_ACCESS_KEY_ID=secret("s3_id"), AWS_SECRET_ACCESS_KEY=secret("s3_key"))
    subprocess.run(["restic", *args], check=True, env=env)


def pg(program: str, host: str, password: str, *args: str) -> None:
    subprocess.run(
        [program, "-h", host, "-U", "postgres", "-d", "polis", "--no-password", *args],
        env=dict(os.environ, PGPASSWORD=password, PGCONNECT_TIMEOUT="15"),
        check=True,
    )


def get(client: Minio, bucket: str, key: str, version: str) -> bytes:
    response = client.get_object(bucket, key, version_id=version)
    try:
        return bytes(response.read())
    finally:
        response.close()
        response.release_conn()


def verify(data: bytes, expected: str) -> None:
    if hashlib.sha256(data).hexdigest() != expected:
        raise ValueError("Контрольная сумма объекта не совпадает")


def transfer(db: psycopg.Connection[Any], client: Minio, folder: Path, restore: bool) -> int:
    total = 0
    for table, bucket in BUCKETS.items():
        name = sql.Identifier("polis", table)
        if restore:
            client.make_bucket(bucket)
            client.set_bucket_versioning(bucket, VersioningConfig(ENABLED))
        rows = db.execute(sql.SQL("SELECT object_key,object_version,sha256 FROM {}").format(name))
        for oid, version, digest in rows:
            key = str(oid)
            file = folder / (table + "-" + key)
            if restore:
                data = file.read_bytes()
                verify(data, digest)
                result = client.put_object(bucket, key, io.BytesIO(data), len(data))
                if not result.version_id or result.version_id == "null":
                    raise RuntimeError("На целевом хранилище нет версий")
                verify(get(client, bucket, key, result.version_id), digest)
                db.execute(
                    sql.SQL("UPDATE {} SET object_version=%s WHERE object_key=%s").format(name),
                    (result.version_id, oid),
                )
            else:
                data = get(client, bucket, key, version)
                verify(data, digest)
                file.write_bytes(data)
            total += 1
    return total


def storage(host: str, key: str) -> Minio:
    return Minio(host + ":9000", access_key="polisstorage", secret_key=key, secure=False)


def backup(folder: Path) -> None:
    password = secret("admin")
    with psycopg.connect(host="db", dbname="polis", user="postgres", password=password) as db:
        db.execute("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ, READ ONLY")
        snap = db.execute("SELECT pg_export_snapshot()").fetchone()
        assert snap
        pg(
            "pg_dump",
            "db",
            password,
            "-Fc",
            "--snapshot",
            snap[0],
            "-f",
            str(folder / "polis.dump"),
        )
        count = transfer(db, storage("minio", secret("storage")), folder, False)
    print("Сохранено объектов", count)
    restic("backup", "--host", "polis", "--tag", "polis-v1", ".")


def restore(folder: Path, snapshot: str) -> None:
    if not re.fullmatch("[a-f0-9]{8,64}", snapshot):
        raise ValueError("Укажите конкретный идентификатор снимка")
    restic("restore", snapshot, "--target", str(folder), "--verify")
    # Restic сохраняет абсолютный путь временного каталога.
    dumps = list(folder.rglob("polis.dump"))
    if len(dumps) != 1:
        raise RuntimeError("Ожидался один дамп")
    host = "restore-db"
    password = secret("restore_admin")
    client = storage("restore-files", secret("restore_storage"))
    if client.list_buckets():
        raise RuntimeError("Целевое хранилище не пусто")
    with psycopg.connect(host=host, dbname="polis", user="postgres", password=password) as db:
        if db.execute("""SELECT 1 FROM pg_namespace WHERE nspname NOT LIKE 'pg_%'
            AND nspname NOT IN ('information_schema','public') UNION ALL
            SELECT 1 FROM pg_class WHERE relnamespace='public'::regnamespace""").fetchone():
            raise RuntimeError("Целевая база не пуста")
        for role in ROLES:
            db.execute(
                sql.SQL("CREATE ROLE {} NOLOGIN NOSUPERUSER NOBYPASSRLS").format(
                    sql.Identifier(role)
                )
            )
    pg("pg_restore", host, password, "--single-transaction", "--exit-on-error", str(dumps[0]))
    with psycopg.connect(host=host, dbname="polis", user="postgres", password=password) as db:
        count = transfer(db, client, dumps[0].parent, True)
        db.execute("UPDATE polis.sessions SET revoked=true")
        db.execute("UPDATE polis.deliveries SET state='dead' WHERE state='pending'")
        db.execute("UPDATE polis.jobs SET lease_until=now() WHERE status='running'")
        if db.execute("SELECT version_num FROM public.alembic_version").fetchone() != ("0008",):
            raise RuntimeError("Проверьте версию схемы")
    print("Восстановлено и проверено объектов", count)


def main(args: list[str]) -> None:
    os.umask(0o077)
    if args in (["init"], ["snapshots"]):
        restic(args[0])
    elif args == ["check"]:
        restic("check", "--read-data")
    else:
        with tempfile.TemporaryDirectory(dir="/tmp") as tmp:
            folder = Path(tmp)
            if args == ["backup"]:
                original = Path.cwd()
                try:
                    os.chdir(folder)
                    backup(folder)
                finally:
                    os.chdir(original)
            elif len(args) == 2 and args[0] == "restore":
                restore(folder, args[1])
            else:
                raise ValueError(
                    "Выберите init, backup, snapshots, check или restore с номером снимка"
                )


if __name__ == "__main__":
    main(sys.argv[1:])

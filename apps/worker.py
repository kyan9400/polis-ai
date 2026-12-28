"""Обработчик принятых версий. Во время чтения файла база не блокируется."""

import hashlib
import time
from typing import Any
from uuid import uuid4

import psycopg
from minio import Minio
from psycopg.rows import dict_row
from psycopg.types.json import Jsonb
from urllib3 import PoolManager, Timeout

from apps.api.settings import secret
from apps.api.storage import BUCKET, LIMIT
from apps.recognition import read
from apps.retrieval import index_batch
from apps.verification import verify

Row = dict[str, Any]
DB = psycopg.Connection[Row]


def take(db: DB) -> Row | None:
    with db.transaction():
        db.execute("""UPDATE jobs SET status='failed',problem='Истекло время обработки',token=NULL,lease_until=NULL
            WHERE document_id IS NOT NULL AND status='running' AND attempts=3 AND lease_until<now()""")
        return db.execute("""WITH candidate AS (
            SELECT claim_id,document_id,seq FROM jobs WHERE document_id IS NOT NULL AND attempts<3
            AND ((status='pending' AND next_at<=now()) OR (status='running' AND lease_until<now()))
            ORDER BY next_at FOR UPDATE SKIP LOCKED LIMIT 1)
          UPDATE jobs j SET status='running',attempts=j.attempts+1,token=gen_random_uuid(),
            problem=NULL,lease_until=now()+interval '10 minutes'
          FROM candidate c JOIN versions v USING(claim_id,document_id,seq)
          WHERE (j.claim_id,j.document_id,j.seq)=(c.claim_id,c.document_id,c.seq)
          RETURNING v.*,j.token,j.attempts,j.revision""").fetchone()


def fetch(client: Minio, job: Row) -> bytes:
    response = client.get_object(BUCKET, str(job["object_key"]), version_id=job["object_version"])
    try:
        data = response.read(LIMIT + 1)
    finally:
        response.close()
        response.release_conn()
    if len(data) != job["bytes"] or hashlib.sha256(data).hexdigest() != job["sha256"]:
        raise ValueError("Контрольная сумма не совпадает")
    return bytes(data)


def finish(db: DB, job: Row, result: Row | None) -> None:
    key = (job["claim_id"], job["document_id"], job["seq"])
    with db.transaction():
        if not db.execute(
            """SELECT 1 FROM jobs WHERE claim_id=%s AND document_id=%s AND seq=%s
               AND token=%s AND status='running' AND lease_until>now() FOR UPDATE""",
            (*key, job["token"]),
        ).fetchone():
            return
        if result is None:
            status = "failed" if job["attempts"] >= 3 else "pending"
            note = "Не удалось обработать файл"
        else:
            status = "done"
            note = None
            if result["chunks"]:
                with db.cursor() as cur:
                    cur.executemany(
                        """INSERT INTO chunks(claim_id,document_id,seq,page,part,body)
                       VALUES(%s,%s,%s,%s,%s,%s)""",
                        [(*key, *part) for part in result["chunks"]],
                    )
            for field in result["fields"]:
                db.execute(
                    """INSERT INTO fields(claim_id,document_id,seq,page,name,raw_value,fragment,confidence)
                    VALUES(%s,%s,%s,%s,%s,%s,%s,%s)""",
                    (
                        *key,
                        field["page"],
                        field["name"],
                        field["value"],
                        field["fragment"],
                        field["confidence"],
                    ),
                )
        db.execute(
            """UPDATE jobs SET status=%s,problem=%s,detected=%s,prediction=%s,methods=%s,token=NULL,lease_until=NULL,
            next_at=now()+interval '15 seconds'*attempts
            WHERE claim_id=%s AND document_id=%s AND seq=%s""",
            (
                status,
                note,
                (result or {}).get("kind"),
                Jsonb(result["prediction"]) if result else None,
                (result or {}).get("methods"),
                *key,
            ),
        )
        db.execute(
            """INSERT INTO audit_log(claim_id,revision,action,trace_id) VALUES(%s,%s,%s,%s)""",
            (key[0], job["revision"], note or "Распознавание завершено", uuid4()),
        )


def review(db: DB) -> bool:
    with db.transaction():
        item = db.execute("SELECT * FROM next_review()").fetchone()
        if not item:
            return False
        issues = verify(item["docs"], item["spec"])
        db.execute("SELECT save_review(%s,%s,%s)", (item["cid"], item["rev"], Jsonb(issues)))
        return True


def run() -> None:
    client = Minio(
        "minio:9000",
        access_key="polisocr",
        secret_key=secret("ocr_key"),
        secure=False,
        region="us-east-1",
        http_client=PoolManager(timeout=Timeout(connect=5, read=30), retries=False),
    )
    while True:
        try:
            with psycopg.connect(
                host="db",
                dbname="polis",
                user="polis_ocr",
                password=secret("ocr"),
                row_factory=dict_row,
                autocommit=True,
                connect_timeout=10,
                options="-c search_path=polis,public -c statement_timeout=15000",
            ) as db:
                while True:
                    reviewed = review(db)
                    job = take(db)
                    if job is None:
                        if not reviewed and not index_batch(db):
                            time.sleep(3)
                        continue
                    try:
                        result = read(fetch(client, job), job["mime"], job["pages"])
                    except Exception as exc:
                        print("Сбой распознавания", type(exc).__name__)
                        result = None
                    finish(db, job, result)
        except psycopg.Error as exc:
            print("Ошибка очереди", type(exc).__name__)
            time.sleep(10)


if __name__ == "__main__":
    run()

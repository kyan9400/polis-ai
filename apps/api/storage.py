"""Закрытое хранилище учебных документов и антивирусная проверка."""

import io
import socket
import struct
import subprocess
import sys
from collections.abc import Iterator
from contextlib import contextmanager
from uuid import UUID

from fastapi import HTTPException
from minio import Minio
from minio.error import MinioException
from urllib3 import PoolManager, Timeout
from urllib3.exceptions import HTTPError

from apps.api.settings import secret

BUCKET = "polis-documents"
QUEUE = "polis-quarantine"
TYPES = {"image/jpeg": "jpg", "image/png": "png", "application/pdf": "pdf"}
LIMIT = 20_000_000


def validate(data: bytes, mime: str) -> int:
    if not data or len(data) > LIMIT or mime not in TYPES:
        raise HTTPException(415, "Нужен непустой PDF, JPEG или PNG до 20 МБ")
    try:
        result = subprocess.run(
            [sys.executable, "-m", "apps.api.inspect_file", mime],
            input=data,
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            timeout=60,
            check=True,
        )
        return int(result.stdout)
    except subprocess.TimeoutExpired as err:
        raise HTTPException(503, "Проверка заняла слишком много времени. Повторите позже") from err
    except (subprocess.SubprocessError, ValueError) as err:
        raise HTTPException(
            422,
            "Проверьте формат и целостность файла. Допустимо до 30 страниц без пароля и активного содержимого",
        ) from err


def scan(data: bytes) -> bool | None:
    try:
        with socket.create_connection(("scanner", 3310), timeout=4) as sock:
            sock.settimeout(35)
            sock.sendall(b"zINSTREAM\0")
            for pos in range(0, len(data), 65536):
                chunk = data[pos : pos + 65536]
                sock.sendall(struct.pack("!I", len(chunk)) + chunk)
            sock.sendall(bytes(4))
            with sock.makefile("rb") as reader:
                answer = b""
                while len(answer) < 1024 and not answer.endswith(b"\0"):
                    char = reader.read(1)
                    if not char:
                        break
                    answer += char
        if answer == b"stream: OK\0":
            return True
        if answer.endswith(b" FOUND\0"):
            return False
    except OSError:
        pass
    return None


@contextmanager
def storage() -> Iterator[Minio]:
    try:
        client = Minio(
            "minio:9000",
            access_key="polisfiles",
            secret_key=secret("files_key"),
            secure=False,
            region="us-east-1",
            http_client=PoolManager(timeout=Timeout(connect=5, read=25), retries=False),
        )
        yield client
    except (HTTPError, MinioException, OSError) as exc:
        raise HTTPException(503, "Хранилище недоступно. Повторите операцию позже") from exc


def put(client: Minio, bucket: str, key: UUID, data: bytes, mime: str) -> str:
    result = client.put_object(
        bucket,
        str(key),
        io.BytesIO(data),
        len(data),
        content_type=mime,
        part_size=LIMIT,
        num_parallel_uploads=1,
    )
    if not result.version_id or result.version_id == "null":
        raise HTTPException(503, "В хранилище не включено версионирование")
    return str(result.version_id)

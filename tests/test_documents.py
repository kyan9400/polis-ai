"""Структура входных файлов и правила комплекта."""

import io

import pytest
from PIL import Image
from pypdf import PdfWriter

from apps.api import storage
from apps.api.documents import completeness
from apps.api.inspect_file import inspect


def pdf(pages=1, locked=False, active=False):
    writer = PdfWriter()
    for _ in range(pages):
        writer.add_blank_page(80, 100)
    if locked:
        writer.encrypt("пароль")
    if active:
        writer.add_attachment("example.txt", b"sample")
    out = io.BytesIO()
    writer.write(out)
    return out.getvalue()


@pytest.mark.parametrize(("fmt", "media"), [("JPEG", "image/jpeg"), ("PNG", "image/png")])
def test_images(fmt, media):
    b = io.BytesIO()
    Image.new("RGB", (10, 10)).save(b, format=fmt)
    assert inspect(b.getvalue(), media) == 1
    with pytest.raises(ValueError):
        inspect(b.getvalue()[:-8], media)
    with pytest.raises(ValueError):
        inspect(b.getvalue(), "application/pdf")


def test_pdf_limit():
    assert inspect(pdf(30), "application/pdf") == 30
    for data in [pdf(31), pdf(locked=True), pdf(active=True), b"invalid"]:
        with pytest.raises(ValueError):
            inspect(data, "application/pdf")


def test_completeness():
    assert completeness({"docs": 0, "examples": []}, {"application", "damage", "extra1"})[
        "missing"
    ] == ["policy"]
    assert completeness({"docs": 2}, {"damage"})["missing"] == []
    assert completeness({"docs": 3, "examples": []}, set())["missing"] == [
        "application",
        "policy",
        "damage",
    ]


def test_offline_scanner(monkeypatch):
    def offline(*args, **kwargs):
        raise TimeoutError

    monkeypatch.setattr(storage.socket, "create_connection", offline)
    assert storage.scan(b"sample") is None


def test_parser_timeout(monkeypatch):
    def slow(*args, **kwargs):
        raise storage.subprocess.TimeoutExpired("проверка", 60)

    monkeypatch.setattr(storage.subprocess, "run", slow)
    with pytest.raises(storage.HTTPException) as error:
        storage.validate(b"example", "application/pdf")
    assert error.value.status_code == 503


@pytest.mark.parametrize(
    ("reply", "expected"),
    [
        (b"stream: OK\x00", True),
        (b"stream: Test FOUND\x00", False),
        (b"stream: ERROR\x00", None),
        (b"", None),
    ],
)
def test_scanner_protocol(monkeypatch, reply, expected):
    from unittest.mock import MagicMock

    sock = MagicMock()
    sock.__enter__.return_value = sock
    sock.makefile.return_value = io.BytesIO(reply)
    monkeypatch.setattr(storage.socket, "create_connection", lambda *a, **kw: sock)
    assert storage.scan(b"abc") is expected
    assert (
        b"".join(call.args[0] for call in sock.sendall.call_args_list)
        == b"zINSTREAM\0\0\0\0\x03abc\0\0\0\0"
    )


def test_download_exact_version(monkeypatch):
    import hashlib
    from contextlib import nullcontext
    from unittest.mock import MagicMock

    from apps.api import documents

    user = MagicMock()
    client = MagicMock()
    monkeypatch.setattr(documents, "find", lambda *args: {"id": "case"})
    monkeypatch.setattr(documents, "storage", lambda: nullcontext(client))
    data = b"demo"
    user.db.execute.return_value.fetchone.return_value = {
        "object_key": "object",
        "object_version": "version-1",
        "bytes": len(data),
        "sha256": hashlib.sha256(data).hexdigest(),
        "mime": "image/png",
    }
    stream = client.get_object.return_value
    stream.read.return_value = data
    response = documents.download("case", "damage", 1, user)
    assert response.body == data
    client.get_object.assert_called_once_with(storage.BUCKET, "object", version_id="version-1")
    assert response.headers["cache-control"] == "no-store"
    assert response.headers["content-disposition"].startswith("attachment")
    stream.read.return_value = b"changed"
    user.reject.side_effect = storage.HTTPException(409)
    with pytest.raises(storage.HTTPException):
        documents.download("case", "damage", 1, user)

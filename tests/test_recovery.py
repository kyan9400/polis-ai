"""Проверки защиты от восстановления поверх работающей системы."""

from unittest.mock import Mock, patch

import pytest

from apps import recovery
from infrastructure.release import application


def test_corrupt_content():
    with pytest.raises(ValueError):
        recovery.verify(b"changed", "0" * 64)


@pytest.mark.parametrize("name", ["latest", "", "../archive", "--help", "1" * 65])
def test_explicit_snapshot(tmp_path, name):
    with pytest.raises(ValueError):
        recovery.restore(tmp_path, name)


def test_refuse_nonempty_target(tmp_path):
    (tmp_path / "polis.dump").write_bytes(b"test")
    client = Mock()
    client.list_buckets.return_value = ["existing"]
    with (
        patch.object(recovery, "secret", return_value="test"),
        patch.object(recovery, "storage", return_value=client),
        patch.object(recovery, "restic"),
        patch.object(recovery, "pg") as pg,
    ):
        with pytest.raises(RuntimeError, match="не пусто"):
            recovery.restore(tmp_path, "a" * 64)
        pg.assert_not_called()


def test_immutable_release():
    digests = {s: "sha256:" + "b" * 64 for s in ["api", "tools", "worker", "web", "recovery"]}
    args = ("kyan9400/polis-ai", "a" * 40, digests, "stage.example.invalid")
    spec = application(*args)["spec"]
    assert spec["source"]["targetRevision"] == "a" * 40
    assert spec["destination"]["namespace"] == "polis-stage"
    digests["api"] = "latest"
    with pytest.raises(ValueError):
        application(*args)

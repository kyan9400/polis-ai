"""При сбое брокера отметка об отправке запрещена."""

import json
from datetime import UTC, datetime
from pathlib import Path
from unittest.mock import MagicMock
from uuid import uuid4

import jsonschema
import pytest

from apps.events import accept, parse_id, payload, publish_one


def example():
    return dict(
        id=uuid4(),
        claim_id=uuid4(),
        topic="claim.created",
        revision=1,
        trace_id=uuid4(),
        created_at=datetime.now(UTC),
        name="Секрет",
    )


def test_envelope():
    row = example()
    data = json.loads(payload(row))
    jsonschema.validate(
        data,
        json.loads(Path("contracts/event.schema.json").read_text(encoding="utf-8")),
        format_checker=jsonschema.FormatChecker(),
    )
    assert "name" not in data and parse_id(payload(row)) == row["id"]


@pytest.mark.parametrize("value", [None, b"", b"null", b"[]", b"{" * 2100, b'{"id":42}', b"\xff"])
def test_bad_event(value):
    assert parse_id(value) is None


@pytest.mark.parametrize("error,queued", [(None, 1), ("Ошибка", 0), (None, 0)])
def test_acknowledgement(error, queued):
    db = MagicMock()
    row = example()
    db.execute.return_value.fetchone.return_value = row
    producer = MagicMock()
    producer.flush.return_value = queued
    producer.produce.side_effect = lambda *a, **kw: kw["on_delivery"](error, None)
    if error or queued:
        with pytest.raises(RuntimeError):
            publish_one(db, producer)
        assert db.execute.call_count == 1
    else:
        assert publish_one(db, producer)
        assert "UPDATE outbox" in db.execute.call_args.args[0]
    assert producer.produce.call_args.kwargs["key"] == str(row["claim_id"]).encode()


def test_forged_event():
    db = MagicMock()
    row = example()
    db.execute.return_value.fetchone.return_value = row
    event = MagicMock()
    event.value.return_value = payload(dict(row, revision=2))
    event.key.return_value = str(row["claim_id"]).encode()
    accept(db, event, None, None)
    assert "rejected_events" in db.execute.call_args.args[0]

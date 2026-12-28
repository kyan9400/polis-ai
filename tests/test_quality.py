"""Экспорт не раскрывает произвольные поля или выдуманные значения."""

import json
import re
from pathlib import Path

import pytest
from pydantic import ValidationError

from apps.api.quality import Rating
from apps.metrics import LABELS, lines


def test_empty_sample():
    sample = dict.fromkeys(LABELS, 0)
    data = "\n".join(lines({**sample, "answer_p95": None, "question": "Секрет", "actor": "id"}))
    assert "polis_answers_24h 0" in data
    assert "answer_p95" not in data and "Секрет" not in data and "actor" not in data


@pytest.mark.parametrize("bad", [-1, float("inf"), float("nan"), "1\nother 1"])
def test_invalid_metric(bad):
    with pytest.raises(ValueError):
        list(lines({**dict.fromkeys(LABELS, 0), "done": bad}))


def test_dashboard_contract():
    config = json.loads(Path("monitoring/quality.json").read_text(encoding="utf-8"))
    data = "\n".join(lines(dict.fromkeys(LABELS, 1)))
    for panel in config["panels"]:
        for metric in re.findall(r"polis_\w+", panel["targets"][0]["expr"]):
            assert f"# TYPE {metric} gauge" in data


def test_no_free_text_feedback():
    with pytest.raises(ValidationError):
        Rating.model_validate({"helpful": "yes"})
    with pytest.raises(ValidationError):
        Rating.model_validate({"helpful": True, "question": "Текст"})

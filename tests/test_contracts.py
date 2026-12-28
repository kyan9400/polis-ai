"""Контракты учебного проекта."""

import json
from pathlib import Path

import pytest
import yaml
from jsonschema import Draft202012Validator, ValidationError
from openapi_spec_validator import validate

root = Path("contracts")


def test_rest():
    validate(yaml.safe_load((root / "openapi.yaml").read_text(encoding="utf-8")))


def test_event():
    schema = json.loads((root / "event.schema.json").read_bytes())
    Draft202012Validator.check_schema(schema)
    validator = Draft202012Validator(schema, format_checker=Draft202012Validator.FORMAT_CHECKER)
    event = json.loads((root / "event.example.json").read_bytes())
    validator.validate(event)
    for extra in ({"passport": "тест"}, {"id": "ошибка"}):
        with pytest.raises(ValidationError):
            validator.validate(event | extra)

from unittest.mock import Mock

import pytest

from apps.api.assistant import EMPTY, LIMITS, Prompt, answer, choose, draft, intent
from apps.retrieval import embed, passages


def test_chunks_are_page_local():
    parts = passages([(1, "а" * 900, None), (2, "Дата ДТП", 0.93)])
    assert [(p, i) for p, i, _ in parts] == [(1, 0), (1, 1), (2, 0)]
    assert parts[0][-1][-96:] == parts[1][-1][:96]
    assert parts[-1][-1] == "Дата ДТП"


def test_draft_only_missing():
    result = draft(
        "ДТП-017", [dict(category="absent", kind="policy"), dict(category="missing", kind="damage")]
    )
    assert "Описание повреждений" in result and "полис" not in result.lower()
    assert draft("ДТП-017", []) == ""


def test_numbers_and_dates():
    assert intent("когда произошла авария?") == ["event_date"]
    assert intent("госномер") == ["plate"]
    assert intent("номер полиса") == ["policy_number"]
    assert intent("период страхования") == ["valid_from", "valid_to"]


def test_corrected_source():
    user = Mock()
    user.db.execute.return_value = [
        dict(
            name="event_date",
            kind="application",
            seq=3,
            page=2,
            body="Дата ДТП 15.12.2025",
            raw_value="15.12.2025",
            verified="15.12.2026",
        )
    ]
    result = answer(user, {"id": 123}, Prompt(question="Дата ДТП", revision=1))
    assert "15.12.2026" in result["text"] and "[1]" in result["text"]
    assert result["sources"][0]["page"] == 2
    assert "15.12.2025" in result["sources"][0]["quote"]


def test_refuse_and_abstain(monkeypatch):
    monkeypatch.delenv("POLIS_E5", raising=False)
    user = Mock()
    assert answer(user, {}, Prompt(question="Размер выплаты", revision=1))["text"] == LIMITS
    user.db.execute.assert_not_called()
    user.db.execute.return_value.fetchall.return_value = []
    assert (
        answer(user, {"id": 123}, Prompt(question="Информация о банке", revision=1))["text"]
        == EMPTY
    )


@pytest.mark.parametrize("content", ['{"ids":[0]}', '{"ids":[9]}', '{"ids":[true]}', "текст"])
def test_bad_model_output(monkeypatch, content):
    monkeypatch.setenv("POLIS_LLM", "local")
    response = Mock()
    response.raise_for_status.return_value.json.return_value = {"message": {"content": content}}
    monkeypatch.setattr("httpx.post", lambda *a, **kw: response)
    rows = [{"body": "первая"}, {"body": "вторая"}]
    assert choose("тест", rows) == (rows, False)


def test_select_valid_citations(monkeypatch):
    monkeypatch.setenv("POLIS_LLM", "local")
    response = Mock()
    response.raise_for_status.return_value.json.return_value = {
        "message": {"content": '{"ids":[2,2],"text":"придуманный ответ"}'}
    }
    monkeypatch.setattr("httpx.post", lambda *a, **kw: response)
    rows = [{"body": "первая"}, {"body": "вторая"}]
    assert choose("тест", rows) == ([rows[1]], True)


def test_wrong_dimension(monkeypatch):
    monkeypatch.setenv("POLIS_E5", "1")
    response = Mock()
    response.raise_for_status.return_value.json.return_value = [[1, 2, 3]]
    monkeypatch.setattr("httpx.post", lambda *a, **kw: response)
    assert embed(["заявление"]) == []

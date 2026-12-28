"""Проверка правил чтения вымышленных страховых документов."""

from apps.recognition import parse, tsv


def test_policy() -> None:
    result = parse(
        [
            (1, "Страховой полис № ДЕМО-00125", None),
            (1, "Период с 01.01.2026 по 31.12.2026", None),
            (2, "Госномер: А123ВС77", None),
        ]
    )
    assert result["kind"] == "policy"
    assert [x["value"] for x in result["fields"]] == [
        "ДЕМО-00125",
        "01.01.2026",
        "31.12.2026",
        "А123ВС77",
    ]
    assert result["fields"][-1]["page"] == 2
    assert all(x["confidence"] is None for x in result["fields"])


def test_uncertain() -> None:
    data = "5\t1\t1\t1\t1\t1\t0\t0\t5\t5\t96\tДата\n5\t1\t1\t1\t1\t2\t6\t0\t5\t5\t62\tДТП:\n5\t1\t1\t1\t1\t3\t12\t0\t8\t5\t95\t15.12.2026"
    result = parse([(1, "Заявление о ДТП", 0.9), *tsv(data, 1)])
    assert result["kind"] == "application"
    assert result["fields"][0]["confidence"] == 0.62
    assert result["fields"][0]["fragment"] == "Дата ДТП: 15.12.2026"


def test_invalid_and_unknown() -> None:
    assert parse([(1, "Дата события: 31.02.2026", None)]) == {"kind": "unknown", "fields": []}
    assert parse([])["kind"] == "unknown"
    assert parse([(1, "Описание повреждений", None)])["kind"] == "damage"
    assert parse([(1, "Страховой полис", None), (2, "Заявление о ДТП", None)])["kind"] == "unknown"


def test_short_text_layer(monkeypatch):
    from apps import recognition

    def native(args, data):
        assert args[0] == "pdftotext"
        return "Госномер: А123ВС77".encode()

    monkeypatch.setattr(recognition, "tool", native)
    result = recognition.read(b"pdf", "application/pdf", 1)
    assert result["methods"] == ["text"]
    assert result["fields"][0]["value"] == "А123ВС77"

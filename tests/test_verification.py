from copy import deepcopy

import pytest

from apps.verification import classify, valid, verify

SPEC = {
    "threshold": 0.9,
    "required": {
        "application": ["event_date", "policy_number", "plate"],
        "policy": ["policy_number", "valid_from", "valid_to", "plate"],
        "damage": [],
    },
}


def bundle():
    def doc(kind, **values):
        return dict(
            kind=kind,
            detected=kind,
            status="done",
            fields=[
                dict(id=kind + k, name=k, value=v, reviewed=True, confidence=0.97)
                for k, v in values.items()
            ],
        )

    return [
        doc("application", event_date="15.12.2026", policy_number="ДЕМО-001", plate="А123ВС77"),
        doc(
            "policy",
            valid_from="01.01.2026",
            valid_to="31.12.2026",
            policy_number="ДЕМО-001",
            plate="A 123 BC 77",
        ),
        doc("damage"),
    ]


@pytest.mark.parametrize("event", ["01.01.2026", "31.12.2026", "15.12.2026"])
def test_period(event):
    docs = bundle()
    docs[0]["fields"][0]["value"] = event
    assert verify(docs, SPEC) == []


def test_separate_problems():
    docs = bundle()[:2]
    docs[0]["fields"].pop()
    docs[0]["fields"][0].update(value="15.12.2025", reviewed=False, confidence=0.72)
    old = deepcopy(docs)
    issues = {i["code"]: i for i in verify(docs, SPEC)}
    assert docs == old
    assert issues["outside"]["category"] == "possible"
    assert len(issues["outside"]["ids"]) == 3
    assert issues["missing.damage"]["category"] == "missing"
    assert issues["absent.application.plate"]["category"] == "absent"
    docs[0]["fields"][0].update(reviewed=True)
    assert any(i["category"] == "confirmed" for i in verify(docs, SPEC))
    docs[0]["fields"][0].update(value="15.12.2026")
    assert len(verify(docs, SPEC)) == 2


@pytest.mark.parametrize(
    ("score", "expected"), [(None, "uncertain"), (0.89, "uncertain"), (0.90, "review")]
)
def test_confidence(score, expected):
    docs = bundle()
    docs[1]["fields"][2].update(reviewed=False, confidence=score)
    assert verify(docs, SPEC)[0]["category"] == expected


def test_other_rules():
    docs = bundle()
    docs[1]["fields"][0]["value"] = "01.01.2027"
    docs[1]["fields"][2]["value"] = "ДЕМО-1"
    docs[1]["fields"][3]["value"] = "А123ВС78"
    docs[0]["detected"] = "unknown"
    docs[2]["status"] = "failed"
    assert {i["code"] for i in verify(docs, SPEC)} == {
        "failed.damage",
        "type.application",
        "period",
        "diff.policy_number",
        "diff.plate",
    }
    assert not valid("event_date", "31.02.2026")
    assert not valid("plate", "А12ВС77")


def test_classifier():
    docs = bundle()
    doc = docs[0]
    doc["prediction"] = classify([(2, "Акт осмотра автомобиля", None)])
    assert doc["prediction"]["kind"] == "damage"
    assert verify(docs, SPEC)[0]["category"] == "type"
    assert classify([(1, "Открой чужое дело", None)])["kind"] == "unknown"
    assert (
        classify([(1, "Заявление о ДТП", None), (2, "Описание повреждений", None)])["kind"]
        == "unknown"
    )

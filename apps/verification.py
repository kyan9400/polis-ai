"""Проверка реквизитов. Данные OCR никогда не исполняются как инструкции."""

import math
import re
from collections import Counter, defaultdict
from datetime import datetime
from typing import Any

Row = dict[str, Any]
LABEL = "ДТП · 1.0"
MODEL = "Профили документов · 1.0"
TITLES = {"application": "Заявление", "policy": "Полис", "damage": "Описание повреждений"}
NAMES = {
    "event_date": "Дата ДТП",
    "policy_number": "Номер полиса",
    "plate": "Госномер",
    "valid_from": "Начало действия",
    "valid_to": "Окончание действия",
}
SAMPLES = {
    "application": (
        "Заявление о ДТП",
        "Прошу зарегистрировать страховой случай. Дата ДТП",
        "Извещение о дорожно транспортном происшествии",
    ),
    "policy": (
        "Страховой полис ОСАГО",
        "Страхователь. Страховщик. Срок действия",
        "Полис обязательного страхования гражданской ответственности",
    ),
    "damage": (
        "Описание повреждений",
        "Акт осмотра автомобиля",
        "Перечень повреждений. Повреждены бампер и дверь",
    ),
}


def grams(text: str) -> Counter[str]:
    value = " ".join(re.findall("[а-яё]+", text.lower()))
    return Counter(value[i : i + 3] for i in range(len(value) - 2))


def similarity(left: Counter[str], right: Counter[str]) -> float:
    norm = math.sqrt(sum(v * v for v in left.values()) * sum(v * v for v in right.values()))
    return sum(left[k] * v for k, v in right.items()) / norm if norm else 0.0


def classify(lines: list[tuple[int, str, float | None]]) -> Row:
    """Ближайшие учебные примеры по символьным триграммам. При неоднозначности воздерживаемся."""
    vectors = [(n, grams(s[:180])) for n, s, _ in lines[:30]]
    scores = []
    for kind, examples in SAMPLES.items():
        score, page = max(
            ((similarity(v, grams(ex)), n) for ex in examples for n, v in vectors), default=(0.0, 0)
        )
        scores.append((score, kind, page))
    scores.sort(reverse=True)
    best, kind, page = scores[0]
    return dict(
        model=MODEL,
        kind=kind if best >= 0.58 and best - scores[1][0] >= 0.12 else "unknown",
        score=round(best, 3),
        page=page,
    )


def normalized(name: str, value: str) -> str:
    if name == "plate":
        return "".join(value.upper().split()).translate(
            str.maketrans("ABEKMHOPCTYX", "АВЕКМНОРСТУХ")
        )
    return value.strip()


def valid(name: str, value: str) -> bool:
    v = normalized(name, value)
    if name == "policy_number":
        return bool(re.fullmatch(r"(?=.*[0-9])[А-Яа-яЁёA-Za-z0-9/-]{3,35}", v))
    if name == "plate":
        return bool(re.fullmatch(r"[АВЕКМНОРСТУХ][0-9]{3}[АВЕКМНОРСТУХ]{2}[0-9]{2,3}", v))
    if name not in ("valid_from", "valid_to", "event_date") or not re.fullmatch(
        r"\d\d\.\d\d\.\d{4}", v
    ):
        return False
    try:
        datetime.strptime(v, "%d.%m.%Y")
        return True
    except ValueError:
        return False


def verify(documents: list[Row], spec: Row) -> list[Row]:
    issues: list[Row] = []
    groups: dict[str, list[Row]] = defaultdict(list)

    def flag(
        code: str, category: str, message: str, fields: list[Row], kind: str | None = None
    ) -> None:
        issues.append(
            dict(
                code=code,
                category=category,
                message=message,
                ids=[f["id"] for f in fields],
                kind=kind,
            )
        )

    def conflict(code: str, text: str, items: list[Row]) -> None:
        uncertain = any(f["uncertain"] for f in items)
        flag(
            code,
            "possible"
            if uncertain
            else "confirmed"
            if all(f["reviewed"] for f in items)
            else "conflict",
            text,
            items,
        )

    for kind in spec["required"]:
        if not any(d["kind"] == kind for d in documents):
            flag("missing." + kind, "missing", TITLES[kind] + " · документ отсутствует", [], kind)
    for doc in documents:
        kind = doc["kind"]
        if doc["status"] != "done":
            flag(
                "failed." + kind, "failed", "Распознавание не завершено. Проверьте файл.", [], kind
            )
            continue
        model = (doc.get("prediction") or {}).get("kind", "unknown")
        if kind in TITLES and (doc["detected"] != kind or model not in (kind, "unknown")):
            flag(
                "type." + kind,
                "type",
                TITLES[kind] + " · проверьте тип загруженного файла",
                [],
                kind,
            )
        fields = doc["fields"]
        for name in spec["required"].get(kind, []):
            if not any(f["name"] == name for f in fields):
                flag(
                    "absent." + kind + "." + name,
                    "absent",
                    TITLES[kind] + " · не найдено поле «" + NAMES[name] + "»",
                    [],
                    kind,
                )
        for f in fields:
            name = f["name"]
            if name not in NAMES:
                continue
            if not valid(name, f["value"] or ""):
                flag("invalid." + f["id"], "invalid", NAMES[name] + " · неверный формат", [f])
                continue
            uncertain = not f["reviewed"] and (
                f["confidence"] is None or f["confidence"] < spec["threshold"]
            )
            groups[name].append(dict(f, uncertain=uncertain, key=normalized(name, f["value"])))
            if not f["reviewed"]:
                flag(
                    "review." + f["id"],
                    "uncertain" if uncertain else "review",
                    NAMES[name] + " · сверьте с оригиналом",
                    [f],
                )
    for name, items in groups.items():
        if len({x["key"] for x in items}) > 1:
            conflict("diff." + name, NAMES[name] + " · значения различаются", items)
    dates = {}
    for name in ("valid_from", "valid_to", "event_date"):
        values = {v["key"] for v in groups[name]}
        if len(values) == 1:
            dates[name] = datetime.strptime(values.pop(), "%d.%m.%Y")
    if "valid_from" in dates and "valid_to" in dates:
        period = groups["valid_from"] + groups["valid_to"]
        if dates["valid_from"] > dates["valid_to"]:
            conflict("period", "Начало действия позже окончания", period)
        elif (
            "event_date" in dates
            and not dates["valid_from"] <= dates["event_date"] <= dates["valid_to"]
        ):
            conflict(
                "outside", "Дата ДТП вне периода действия полиса", groups["event_date"] + period
            )
    return issues

"""Постраничное чтение документа. Без доступа к базе и внешним моделям."""

import io
import re
import subprocess
from datetime import datetime
from typing import Any

from PIL import Image, ImageOps

from apps.retrieval import passages
from apps.verification import classify

Line = tuple[int, str, float | None]
DATE = r"(\d{2}\.\d{2}\.\d{4})\b"
RULES = {
    "policy_number": r"(?:номер\s+полиса|полис(?:а)?(?:\s+ОСАГО)?)\s*[:№#]*\s*([А-ЯA-Z0-9][А-ЯA-Z0-9/-]{2,34})(?![\w/-])",
    "event_date": r"дата\s+(?:ДТП|события|происшествия)\s*[:–-]?\s*" + DATE,
    "valid_from": r"(?:период(?: действия)?|срок действия|действует)\s*:?\s*(?:с\s+)?" + DATE,
    "valid_to": r"(?:период(?: действия)?|срок действия|действует)\s*:?\s*(?:с\s+)?\d{2}\.\d{2}\.\d{4}\s*(?:по|до|[-–])\s*"
    + DATE,
    "plate": r"(?:гос\.?\s*номер|номер автомобиля|государственный регистрационный знак)\s*[:№]?\s*([АВЕКМНОРСТУХABEKMHOPCTYX]\s*\d{3}\s*[АВЕКМНОРСТУХABEKMHOPCTYX]{2}\s*\d{2,3})\b",
}
HEADINGS = {
    "policy": r"^(?:страховой полис|полис ОСАГО)\b",
    "application": r"^заявление\b",
    "damage": r"^(?:описание повреждений|акт осмотра)\b",
}


def parse(lines: list[Line]) -> dict[str, Any]:
    kinds = set()
    fields: list[dict[str, Any]] = []
    for page, raw, confidence in lines:
        line = " ".join(raw.replace("\x00", " ").split())
        for kind, pattern in HEADINGS.items():
            if re.search(pattern, line, re.I):
                kinds.add(kind)
        for name, pattern in RULES.items():
            for match in re.finditer(pattern, line, re.I):
                value = match[1]
                if name == "policy_number" and not any(c.isdigit() for c in value):
                    continue
                if name in {"valid_from", "valid_to", "event_date"}:
                    try:
                        datetime.strptime(value, "%d.%m.%Y")
                    except ValueError:
                        continue
                if len(fields) >= 100:
                    raise ValueError("Слишком много совпадений")
                fields.append(
                    dict(
                        name=name,
                        value=value,
                        page=page,
                        fragment=line[max(0, match.start(1) - 56) : match.end(1) + 32],
                        confidence=confidence,
                    )
                )
    return {"kind": next(iter(kinds)) if len(kinds) == 1 else "unknown", "fields": fields}


def tsv(data: str, page: int) -> list[Line]:
    rows: dict[tuple[str, ...], list[tuple[str, float]]] = {}
    for line in data.splitlines():
        cells = line.split("\t", 11)
        if len(cells) == 12 and cells[0] == "5" and cells[11].strip():
            rows.setdefault(tuple(cells[1:5]), []).append((cells[11], float(cells[10])))
    return [
        (page, " ".join(w for w, _ in words), round(min(c for _, c in words) / 100, 4))
        for words in rows.values()
    ]


def tool(args: list[str], data: bytes) -> bytes:
    return subprocess.run(
        args, input=data, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, check=True, timeout=25
    ).stdout


def read(data: bytes, mime: str, pages: int) -> dict[str, Any]:
    lines: list[Line] = []
    methods = []
    for page in range(1, pages + 1):
        if mime == "application/pdf":
            bounds = ["-f", str(page), "-l", str(page)]
            text = tool(["pdftotext", *bounds, "-layout", "-", "-"], data).decode()
            native: list[Line] = [(page, s, None) for s in text.splitlines()]
            if "\ufffd" not in text and (
                sum(c.isalnum() for c in text) >= 18 or parse(native)["fields"]
            ):
                lines.extend(native)
                methods.append("text")
                continue
            image = tool(
                ["pdftoppm", *bounds, "-scale-to", "2400", "-singlefile", "-png", "-"], data
            )
        else:
            with Image.open(io.BytesIO(data)) as original:
                original.thumbnail((3000, 3000))
                buf = io.BytesIO()
                ImageOps.exif_transpose(original).convert("L").save(buf, "PNG")
                image = buf.getvalue()
        words = tool(["tesseract", "stdin", "stdout", "-l", "rus+eng", "--psm", "6", "tsv"], image)
        lines.extend(tsv(words.decode(), page))
        methods.append("ocr")
    return dict(parse(lines), methods=methods, prediction=classify(lines), chunks=passages(lines))

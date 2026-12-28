"""Загрузка вымышленного скана через API и ожидание результата с проверкой прав."""

import io
import time
from contextlib import closing
from pathlib import Path
from uuid import uuid4

from PIL import Image, ImageDraw, ImageFont

from checks.documents import login


def sample() -> bytes:
    font = next(
        p
        for p in (
            Path("C:/Windows/Fonts/arial.ttf"),
            Path("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"),
        )
        if p.exists()
    )
    img = Image.new("RGB", (1400, 600), "white")
    ImageDraw.Draw(img).multiline_text(
        (70, 70),
        "Заявление о ДТП\nДата ДТП: 15.12.2026\nГосномер: А123ВС77",
        fill="black",
        font=ImageFont.truetype(str(font), 56),
        spacing=36,
    )
    buf = io.BytesIO()
    img.save(buf, "PNG")
    return buf.getvalue()


def run() -> None:
    with (
        closing(login("operator")) as op,
        closing(login("specialist")) as sp,
        closing(login("operator2")) as other,
    ):
        people = {p["login"]: p["id"] for p in op.get("specialists").raise_for_status().json()}
        case = (
            op.post(
                "claims",
                headers={"Idempotency-Key": str(uuid4())},
                json={
                    "name": "Учебная Сверка",
                    "time": "17:00",
                    "specialist": people["specialist"],
                },
            )
            .raise_for_status()
            .json()
        )
        base = "claims/" + case["id"]
        path = base + "/documents"
        r = op.put(
            path + "/application?revision=1",
            content=sample(),
            headers={"Content-Type": "image/png"},
        )
        assert r.status_code == 201, (r.status_code, r.text)
        assert other.get(path).status_code == 404
        for _ in range(60):
            data = sp.get(path).raise_for_status().json()["versions"][0]
            if data["status"] in ("done", "failed"):
                break
            time.sleep(3)
        assert data["status"] == "done", data["status"]
        assert data["methods"] == ["ocr"] and data["detected"] == "application"
        assert any(
            f["name"] == "event_date"
            and f["value"] == "15.12.2026"
            and f["page"] == 1
            and f["fragment"]
            and f["confidence"] is not None
            for f in data["fields"]
        )
        op.patch(
            base + "/assignment", json={"revision": 2, "specialist": people["second"]}
        ).raise_for_status()
        assert sp.get(path).status_code == 404
        for session in (op, sp, other):
            session.post("auth/logout").raise_for_status()
        print("Скан распознан, дата и источник проверены. Доступ прежнего специалиста отозван.")


if __name__ == "__main__":
    run()

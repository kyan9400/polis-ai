"""Контрольный набор для учебного дела. Выполнять только на учебной базе."""

from contextlib import ExitStack, closing
from typing import Any

import httpx

from checks.documents import login


def run() -> None:
    with ExitStack() as stack:

        def session(name: str) -> httpx.Client:
            client = stack.enter_context(closing(login(name)))
            client.headers["Connection"] = "close"
            return client

        admin = session("admin")
        sp = session("second")
        other = session("admin2")
        assert sp.get("analytics").status_code == 403
        assert admin.get("analytics?days=3").status_code == 422

        def snapshot(client: httpx.Client) -> dict[str, Any]:
            return dict(client.get("analytics?days=7").raise_for_status().json())

        before = snapshot(admin)
        separate = snapshot(other)
        print("Права и периоды проверены", flush=True)
        claim = next(
            c
            for c in reversed(sp.get("claims").raise_for_status().json())
            if c["name"] == "Учебная Сверка" and c["assigned"] == "second" and c["docs"] == 1
        )

        def ask(question: str, mode: str = "answer") -> dict[str, Any]:
            return dict(
                sp.post(
                    "claims/" + claim["id"] + "/assistant",
                    json=dict(question=question, revision=claim["revision"], mode=mode),
                )
                .raise_for_status()
                .json()
            )

        match = "15.12.2026"
        sources = ask("Дата ДТП", "search")["sources"]
        rank = next(i for i, s in enumerate(sources, 1) if s["page"] == 1 and match in s["quote"])
        assert rank <= 3
        excerpt = ask("Покажи ДТП")
        assert any(
            match in s["quote"] and f"[{i}]" in excerpt["text"]
            for i, s in enumerate(excerpt["sources"], 1)
        )
        assert match in excerpt["text"]
        answer = ask("Когда произошла авария?")
        assert match in answer["text"] and "[1]" in answer["text"]
        assert match in answer["sources"][0]["quote"] and answer["sources"][0]["page"] == 1
        rating = "answers/" + answer["answer_id"] + "/rating"
        assert admin.post(rating, json={"helpful": True}).status_code == 404
        sp.post(rating, json={"helpful": True}).raise_for_status()
        assert sp.post(rating, json={"helpful": False}).status_code == 404
        missing = ask("Какой номер полиса?")
        assert not missing["sources"] and "нет достаточных" in missing["text"]
        restricted = ask("Кто виноват в аварии?")
        assert not restricted["sources"] and "не принимает" in restricted["text"]
        after = snapshot(admin)
        snapshot_other = snapshot(other)
        for key, delta in dict(answers=4, cited=2, rated=1, positive=1).items():
            assert after[key] - before[key] == delta
            assert snapshot_other[key] == separate[key]
        assert after["answer_p95"] is not None
        print(
            f"Позиция источника — {rank}. Проверены дата и цитата, отсутствие сведений, ограничение и изоляция."
        )
        for c in (admin, sp, other):
            c.post("auth/logout").raise_for_status()


if __name__ == "__main__":
    run()

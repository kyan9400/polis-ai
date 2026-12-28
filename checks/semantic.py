"""Проверка поиска без совпадений по словам на учебном деле этапа 7."""

import time
from contextlib import closing

from checks.documents import login


def run() -> None:
    with closing(login("second")) as sp:
        item = next(
            c
            for c in reversed(sp.get("claims").raise_for_status().json())
            if c["name"] == "Учебная Сверка" and c["docs"] == 1 and c["assigned"] == "second"
        )
        for _ in range(10):
            data = (
                sp.post(
                    "claims/" + item["id"] + "/assistant",
                    json=dict(
                        revision=item["revision"],
                        mode="search",
                        question="В какой день случилось столкновение?",
                    ),
                )
                .raise_for_status()
                .json()
            )
            if "E5" in data["method"]:
                assert "15.12.2026" in data["sources"][0]["quote"]
                print("E5 и pgvector нашли дату ДТП без совпадений слов.")
                sp.post("auth/logout").raise_for_status()
                return
            time.sleep(5)
        raise RuntimeError("Векторный индекс ещё не готов или для документа нет совпадений")


if __name__ == "__main__":
    run()

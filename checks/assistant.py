"""Проверка на синтетическом деле, созданном checks.recognition."""

from contextlib import closing

from checks.documents import login


def run() -> None:
    with (
        closing(login("second")) as sp,
        closing(login("operator")) as op,
        closing(login("specialist")) as prev,
        closing(login("operator2")) as other,
    ):
        item = next(
            c
            for c in reversed(sp.get("claims").raise_for_status().json())
            if c["name"] == "Учебная Сверка" and c["docs"] == 1 and c["assigned"] == "second"
        )
        endpoint = "claims/" + item["id"] + "/assistant"
        body = dict(revision=item["revision"], question="Когда произошла авария?")
        assert other.post(endpoint, json=body).status_code == 404
        assert prev.post(endpoint, json=body).status_code == 404
        assert op.post(endpoint, json={**body, "mode": "draft"}).status_code == 403
        assert sp.post(endpoint, json={**body, "revision": item["revision"] + 1}).status_code == 409
        result = sp.post(endpoint, json=body).raise_for_status().json()
        assert "15.12.2026" in result["text"] and result["sources"][0]["page"] == 1
        print("Права, версия и цитата проверены.", flush=True)
        for mode, query in [("search", "Дата ДТП"), ("analysis", ""), ("draft", "")]:
            result = (
                sp.post(endpoint, json={**body, "mode": mode, "question": query})
                .raise_for_status()
                .json()
            )
            if mode == "search":
                assert any("15.12.2026" in s["quote"] for s in result["sources"])
            else:
                assert "полис" in result["text"].lower()
                if mode == "draft":
                    assert "заявлен" not in result["text"].lower() and result["editable"]
            print(result["method"], flush=True)
        for c in (sp, op, prev, other):
            c.post("auth/logout").raise_for_status()


if __name__ == "__main__":
    run()

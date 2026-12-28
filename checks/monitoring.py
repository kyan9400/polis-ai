"""Проверка панели и фактического сбора через прокси источника Grafana."""

from pathlib import Path

import httpx


def run() -> None:
    with httpx.Client(
        base_url="http://127.0.0.1:3413",
        trust_env=False,
        timeout=90,
        auth=("admin", Path(".secrets/grafana").read_text().strip()),
    ) as client:
        dashboard = (
            client.get("/api/dashboards/uid/polis-quality").raise_for_status().json()["dashboard"]
        )
        assert len(dashboard["panels"]) == 10
        for query in ('up{job="polis"}', "polis_answers_24h"):
            data = (
                client.get(
                    "/api/datasources/proxy/uid/polis-prom/api/v1/query", params={"query": query}
                )
                .raise_for_status()
                .json()["data"]["result"]
            )
            assert len(data) == 1
            if query.startswith("up"):
                assert data[0]["value"][1] == "1"
        print("Панель загружена. Prometheus получает показатели из PostgreSQL.")


if __name__ == "__main__":
    run()

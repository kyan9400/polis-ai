"""Исходящие вебхуки. Адрес задаётся оператором стенда вне API."""

import hashlib
import hmac
import os
import time
from dataclasses import dataclass
from datetime import datetime
from uuid import UUID

import httpx

from apps.api.settings import secret
from apps.events import DB, connect, payload


@dataclass(frozen=True)
class Route:
    department: UUID
    url: str
    since: datetime

    @property
    def destination(self) -> str:
        return hashlib.sha256(self.url.encode()).hexdigest()


def route() -> Route | None:
    url = os.getenv("POLIS_HOOK_URL", "")
    if not url:
        return None
    target = httpx.URL(url)
    if (
        target.scheme != "https"
        or not target.host
        or target.userinfo
        or target.fragment
        or target.query
    ):
        raise ValueError("Нужен адрес HTTPS без пароля, параметров и фрагмента")
    since = datetime.fromisoformat(os.environ["POLIS_HOOK_FROM"])
    if not since.tzinfo:
        raise ValueError("Для начала доставки нужен часовой пояс")
    return Route(UUID(os.environ["POLIS_HOOK_DEPARTMENT"]), str(target), since)


def send(client: httpx.Client, url: str, key: str, body: bytes, eid: UUID) -> int:
    stamp = str(int(time.time()))
    signature = hmac.digest(key.encode(), stamp.encode() + b"." + body, "sha256").hex()
    headers = {
        "Content-Type": "application/json",
        "Idempotency-Key": str(eid),
        "X-Polis-Timestamp": stamp,
        "X-Polis-Signature": "sha256=" + signature,
    }
    try:
        with client.stream(
            "POST", url, content=body, headers=headers, follow_redirects=False
        ) as response:
            return response.status_code
    except httpx.HTTPError:
        return 0


def outcome(code: int, attempt: int) -> tuple[str, int]:
    if 200 <= code < 300:
        return "sent", 0
    retry = code in (0, 408, 425, 429) or 500 <= code < 600
    if not retry or attempt >= 5:
        return "dead", 0
    return "pending", (15, 60, 300, 900)[attempt - 1]


def deliver(db: DB, client: httpx.Client, target: Route, key: str) -> bool:
    with db.transaction():
        row = db.execute(
            """SELECT e.*,d.attempts,d.destination FROM deliveries d JOIN outbox e ON e.id=d.event_id
          WHERE d.state='pending' AND d.next_at<=now() AND d.department_id=%s
          ORDER BY d.next_at,d.event_id LIMIT 1 FOR UPDATE OF d SKIP LOCKED""",
            (target.department,),
        ).fetchone()
        if not row:
            return False
        if row["destination"] != target.destination or row["created_at"] < target.since:
            code = -1
        else:
            code = send(client, target.url, key, payload(row), row["id"])
        state, delay = outcome(code, row["attempts"] + 1)
        db.execute(
            """UPDATE deliveries SET attempts=attempts+1,state=%s,last_code=%s,
            next_at=clock_timestamp()+%s*interval '1 second',
            sent_at=CASE WHEN %s THEN clock_timestamp() END WHERE event_id=%s""",
            (state, code, delay, state == "sent", row["id"]),
        )
        return True


def dispatch(target: Route) -> None:
    key = secret("hook_key")
    if len(key) < 32:
        raise ValueError("Слишком короткий ключ")
    with connect() as db, httpx.Client(timeout=5, trust_env=False) as client:
        while True:
            if not deliver(db, client, target, key):
                time.sleep(2)

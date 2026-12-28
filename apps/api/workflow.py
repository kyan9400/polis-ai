"""События доступного дела, уведомления исполнителя и контроль вебхуков."""

from typing import Literal
from uuid import UUID

from fastapi import APIRouter, Depends, Query

from apps.api.access import READ, Row, User, boundary, find
from apps.events import envelope

router = APIRouter(prefix="/api/v1", dependencies=[Depends(boundary)])
LABELS = {
    "claim.created": "Дело зарегистрировано",
    "claim.assigned": "Назначен исполнитель",
    "document.accepted": "Принят документ",
    "check.completed": "Сверка завершена",
    "field.corrected": "Реквизит сверен",
    "claim.transitioned": "Статус дела изменён",
    "job.retried": "Обработка запущена повторно",
}


@router.get("/claims/{number}/events", summary="Прочитать события доступного дела после позиции")
def events(
    number: str,
    user: User,
    after: int = Query(0, ge=0, le=9223372036854775807),
    limit: int = Query(50, ge=1, le=100),
) -> Row:
    claim = find(user, number)
    rows = user.db.execute(
        """SELECT * FROM outbox WHERE claim_id=%s AND position>%s
       ORDER BY position LIMIT %s""",
        (claim["id"], after, limit + 1),
    ).fetchall()
    return dict(
        items=[envelope(r) for r in rows[:limit]],
        after=rows[min(limit, len(rows)) - 1]["position"] if rows else after,
        more=len(rows) > limit,
    )


@router.get("/notifications", summary="Последние уведомления по назначенным делам")
def notices(user: User, unread: bool = False, limit: int = Query(50, ge=1, le=100)) -> Row:
    user.require(*READ)
    rows = user.db.execute(
        """SELECT n.event_id AS id,n.created_at,n.read_at,
        c.sample->>'id' AS number,e.topic,e.revision
        FROM notices n JOIN claims c ON c.id=n.claim_id JOIN outbox e ON e.id=n.event_id
        WHERE n.recipient=%s AND (NOT %s OR n.read_at IS NULL)
        ORDER BY n.created_at DESC,n.event_id DESC LIMIT %s""",
        (user.uid, unread, limit),
    ).fetchall()
    for r in rows:
        r["title"] = LABELS[r["topic"]]
    return dict(items=rows)


@router.put("/notifications/{eid}/read", summary="Пометить своё уведомление прочитанным")
def mark(eid: UUID, user: User) -> Row:
    user.require(*READ)
    row = user.db.execute(
        """UPDATE notices SET read_at=coalesce(read_at,clock_timestamp())
        WHERE event_id=%s AND recipient=%s RETURNING read_at""",
        (eid, user.uid),
    ).fetchone()
    if not row:
        user.reject(404)
    return dict(read_at=row["read_at"])


@router.get("/integrations/deliveries", summary="Последние доставки вебхуков отдела")
def deliveries(user: User, state: Literal["dead", "pending", "sent"] = "dead") -> Row:
    user.require("admin")
    rows = user.db.execute(
        """SELECT event_id,state,attempts,last_code,sent_at,
        CASE WHEN state='pending' THEN next_at END AS scheduled
        FROM deliveries WHERE department_id=%s AND state=%s
        ORDER BY next_at DESC,event_id DESC LIMIT 100""",
        (user.dep, state),
    ).fetchall()
    return dict(items=rows)


@router.post(
    "/integrations/deliveries/{eid}/retry", summary="Вернуть остановленную доставку в очередь"
)
def retry(eid: UUID, user: User) -> Row:
    user.require("admin")
    row = user.db.execute(
        """UPDATE deliveries SET attempts=0,next_at=clock_timestamp(),
        state='pending',last_code=NULL WHERE event_id=%s AND department_id=%s AND state='dead'
        RETURNING event_id""",
        (eid, user.dep),
    ).fetchone()
    if not row:
        user.reject(404)
    user.log("Повторная отправка вебхука", eid)
    return {"state": "pending"}

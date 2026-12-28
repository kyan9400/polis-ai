"""Оценка ответа и сводка текущего отдела."""

from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Response
from pydantic import StrictBool

from apps.api.access import Input, Row, User, boundary

router = APIRouter(prefix="/api/v1", dependencies=[Depends(boundary)])


class Rating(Input):
    helpful: StrictBool


@router.post("/answers/{aid}/rating", summary="Однократная оценка своего ответа")
def rate(aid: UUID, body: Rating, user: User) -> Row:
    if not user.db.execute(
        "UPDATE answer_stats SET helpful=%s WHERE id=%s AND helpful IS NULL RETURNING id",
        (body.helpful, aid),
    ).fetchone():
        user.reject(404)
    return {"saved": True}


@router.get("/analytics", summary="Качество обработки в отделе администратора")
def summary(user: User, response: Response, days: int = 7) -> Row:
    user.require("admin")
    if days not in (1, 7, 30):
        raise HTTPException(422, "Выберите 1, 7 или 30 дней")
    row = user.db.execute("SELECT department_quality(%s) AS summary", (days,)).fetchone()
    if not row or not row["summary"]:
        user.reject()
    response.headers["Cache-Control"] = "no-store"
    user.log("Просмотр аналитики отдела")
    return dict(days=days, **row["summary"])

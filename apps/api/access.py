"""Вход и текущие права. Каждая операция заново проверяет членство в отделе."""

import os
import secrets
from collections.abc import Iterator
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from threading import BoundedSemaphore
from typing import Annotated, Any, Literal, NoReturn
from uuid import UUID

import jwt
import psycopg
import redis
from argon2 import PasswordHasher
from argon2.exceptions import VerificationError
from fastapi import APIRouter, Depends, HTTPException, Request, Response
from psycopg.rows import dict_row
from psycopg.types.json import Jsonb
from pydantic import BaseModel, ConfigDict, Field

from apps.api.settings import secret

Role = Literal["admin", "operator", "specialist", "expert", "lead", "auditor", "engineer"]
Row = dict[str, Any]
DB = psycopg.Connection[Row]
COOKIE = "polis_sid"
TTL = 900
VERIFY_LIMIT = BoundedSemaphore(2)
HASHER = PasswordHasher()
DUMMY = HASHER.hash(secrets.token_urlsafe(32))
LIMIT = redis.Redis(host="redis", socket_connect_timeout=5, socket_timeout=5)
READ = {"operator", "specialist", "lead", "expert"}


def connect() -> Iterator[DB]:
    with psycopg.connect(
        host="db",
        dbname="polis",
        user="polis_web",
        password=secret("web"),
        row_factory=dict_row,
        connect_timeout=12,
        options="-c search_path=polis,public -c statement_timeout=10000",
    ) as db:
        yield db


Database = Annotated[DB, Depends(connect, scope="function")]


def event(
    db: DB,
    action: str,
    actor: UUID | None = None,
    department: UUID | None = None,
    target: UUID | None = None,
) -> None:
    db.execute(
        "INSERT INTO security_events(actor,department_id,action,target) VALUES(%s,%s,%s,%s)",
        (actor, department, action, target),
    )


def deny(
    db: DB, code: int, action: str, actor: UUID | None = None, department: UUID | None = None
) -> NoReturn:
    event(db, action, actor, department)
    db.commit()
    raise HTTPException(
        code,
        {
            401: "Требуется повторный вход",
            403: "Доступ запрещён",
            404: "Запись не найдена",
            409: "Данные изменились. Обновите страницу",
            429: "Слишком много попыток. Повторите позже",
        }[code],
    )


def boundary(request: Request, response: Response) -> None:
    response.headers["Cache-Control"] = "no-store"
    if request.headers.get("sec-fetch-site") == "cross-site":
        raise HTTPException(403, "Нужен запрос из приложения")
    if request.url.path.endswith("/auth/me") and not request.cookies.get(COOKIE):
        raise HTTPException(401, "Требуется повторный вход")
    if request.method != "GET" and request.headers.get("x-polis") != "1":
        raise HTTPException(403, "Нужен запрос из приложения")


router = APIRouter(prefix="/api/v1", dependencies=[Depends(boundary)])


class Input(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Login(Input):
    login: str = Field(pattern="^[a-z0-9]{1,48}$")
    password: str = Field(min_length=1, max_length=256)


class Grant(Input):
    role: Role
    active: bool


def issue(actor: UUID, sid: UUID, now: datetime) -> str:
    return jwt.encode(
        {
            "iss": "polis",
            "aud": "polis-web",
            "sub": str(actor),
            "jti": str(sid),
            "iat": now,
            "exp": now + timedelta(seconds=TTL),
        },
        secret("jwt"),
        algorithm="HS256",
    )


def decode(token: str) -> tuple[UUID, UUID]:
    data = jwt.decode(
        token,
        secret("jwt"),
        algorithms=["HS256"],
        issuer="polis",
        audience="polis-web",
        options={"require": ["exp", "iat", "jti", "sub"]},
    )
    return UUID(data["sub"]), UUID(data["jti"])


@router.post("/auth/login", summary="Войти в рабочее пространство")
def login(body: Login, db: Database, request: Request, response: Response) -> Row:
    addr = request.client.host if request.client else "local"
    key = "polis:login:" + body.login
    for bucket, limit in [(key, 8), ("polis:source:" + addr, 100)]:
        with LIMIT.pipeline() as pipe:
            pipe.incr(bucket)
            pipe.expire(bucket, 300, nx=True)
            attempts = pipe.execute()[0]
        if attempts > limit:
            deny(db, 429, "Лимит входов")
    row = db.execute(
        """SELECT u.id,u.password_hash,m.department_id,m.active,u.enabled
      FROM users u JOIN memberships m ON m.user_id=u.id WHERE subject=%s
      ORDER BY m.active DESC,m.department_id LIMIT 1""",
        (body.login,),
    ).fetchone()
    try:
        with VERIFY_LIMIT:
            valid: bool = HASHER.verify((row or {}).get("password_hash") or DUMMY, body.password)
    except VerificationError:
        valid = False
    if not row or not valid or not row["enabled"] or not row["active"]:
        event(
            db, "Отказ во входе", row["id"] if row else None, row["department_id"] if row else None
        )
        db.commit()
        raise HTTPException(401, "Неверный логин или пароль")
    db.execute("SELECT pg_advisory_xact_lock(hashtext(%s))", (str(row["id"]),))
    if (
        db.execute(
            "SELECT FROM memberships WHERE user_id=%s AND department_id=%s AND active",
            (row["id"], row["department_id"]),
        ).fetchone()
        is None
    ):
        deny(db, 401, "Отказ во входе")
    LIMIT.delete(key)
    now = datetime.now(UTC)
    result = db.execute(
        "INSERT INTO sessions(actor,department_id,expires_at) VALUES(%s,%s,%s) RETURNING id",
        (row["id"], row["department_id"], now + timedelta(seconds=TTL)),
    ).fetchone()
    assert result
    event(db, "Вход", row["id"], row["department_id"])
    response.set_cookie(
        COOKIE,
        issue(row["id"], result["id"], now),
        httponly=True,
        secure=os.getenv("POLIS_LOCAL_HTTP") != "1",
        samesite="strict",
        path="/api/v1",
        max_age=TTL,
    )
    return {"срок": TTL}


@dataclass
class Access:
    db: DB
    uid: UUID
    dep: UUID
    sid: UUID
    role: str
    profile: Row

    def log(self, action: str, target: UUID | None = None) -> None:
        event(self.db, action, self.uid, self.dep, target)

    def reject(self, code: int = 403) -> NoReturn:
        deny(self.db, code, "Доступ отклонён", self.uid, self.dep)

    def require(self, *roles: str) -> None:
        if self.role not in roles:
            self.reject()


def authenticated(request: Request, db: Database) -> Access:
    try:
        uid, sid = decode(request.cookies.get(COOKIE, ""))
    except (jwt.InvalidTokenError, ValueError, TypeError):
        deny(db, 401, "Недействительный сеанс")
    db.execute("SELECT set_config('polis.actor',%s,true)", (str(uid),))
    row = db.execute(
        """SELECT m.role,m.department_id,d.name AS department,u.subject AS login,s.expires_at
       FROM sessions s JOIN users u ON u.id=s.actor JOIN departments d ON d.id=s.department_id
       JOIN memberships m ON m.user_id=u.id AND m.department_id=d.id
       WHERE s.id=%s AND s.actor=%s AND NOT s.revoked AND s.expires_at>now() AND u.enabled AND m.active
       FOR SHARE OF s""",
        (sid, uid),
    ).fetchone()
    if not row:
        deny(db, 401, "Сеанс завершён", uid)
    dep = row["department_id"]
    db.execute("SELECT set_config('polis.department',%s,true)", (str(dep),))
    return Access(db, uid, dep, sid, row["role"], row)


User = Annotated[Access, Depends(authenticated, scope="function")]


@router.get("/auth/me", summary="Текущая роль и отдел")
def me(user: User) -> Row:
    return user.profile


@router.post("/auth/logout", summary="Завершить сеанс")
def logout(user: User, response: Response) -> Row:
    user.db.execute("UPDATE sessions SET revoked=true WHERE id=%s", (user.sid,))
    user.log("Выход")
    response.delete_cookie(COOKIE, path="/api/v1")
    return {"выход": True}


@router.get("/security", summary="Журнал безопасности своего подразделения")
def security(user: User) -> list[Row]:
    user.require("auditor", "admin")
    result = user.db.execute(
        """SELECT e.id,e.created_at,e.action,e.trace,u.subject AS login,e.target
        FROM security_events e LEFT JOIN users u ON u.id=e.actor
        WHERE e.department_id=%s ORDER BY e.id DESC LIMIT 100""",
        (user.dep,),
    ).fetchall()
    user.log("Просмотр журнала")
    return result


@router.get("/members", summary="Сотрудники своего подразделения")
def members(user: User) -> list[Row]:
    user.require("admin")
    return user.db.execute(
        """SELECT u.id,u.subject AS login,m.role,m.active FROM memberships m
       JOIN users u ON u.id=m.user_id WHERE m.department_id=%s ORDER BY u.subject""",
        (user.dep,),
    ).fetchall()


@router.patch("/members/{uid}", summary="Изменить роль или приостановить доступ")
def change(uid: UUID, body: Grant, user: User) -> Row:
    user.require("admin")
    if uid == user.uid:
        user.reject()
    user.db.execute("SELECT pg_advisory_xact_lock(hashtext(%s))", (str(uid),))
    old = user.db.execute(
        "SELECT role,active FROM memberships WHERE user_id=%s AND department_id=%s FOR UPDATE",
        (uid, user.dep),
    ).fetchone()
    if not old:
        user.reject(404)
    user.db.execute(
        "UPDATE memberships SET role=%s,active=%s WHERE user_id=%s AND department_id=%s",
        (body.role, body.active, uid, user.dep),
    )
    user.db.execute(
        "UPDATE sessions SET revoked=true WHERE actor=%s AND department_id=%s AND NOT revoked",
        (uid, user.dep),
    )
    user.log(
        f"Доступ: {old['role']} → {body.role}, " + ("включён" if body.active else "отключён"), uid
    )
    return {"обновлено": True}


@router.get("/claims", summary="Очередь доступных учебных дел")
def claims(user: User) -> list[Row]:
    user.require(*READ)
    rows = user.db.execute(
        """SELECT c.sample,c.revision,CASE WHEN NOT coalesce(k.complete,false) THEN 1
              WHEN EXISTS(SELECT FROM findings f WHERE f.claim_id=c.id AND f.revision=c.revision
                 AND f.evidence->>'category'='missing') THEN 2
              WHEN EXISTS(SELECT FROM findings f WHERE f.claim_id=c.id AND f.revision=c.revision AND f.blocking) THEN 1
              ELSE 0 END AS risk
            FROM claims c LEFT JOIN checks k ON k.claim_id=c.id AND k.revision=c.revision
            WHERE c.department_id=%s AND c.sample IS NOT NULL ORDER BY c.number""",
        (user.dep,),
    ).fetchall()
    user.log("Просмотр очереди")
    return [dict(row["sample"], revision=row["revision"], risk=row["risk"]) for row in rows]


def find(user: Access, number: str) -> Row:
    user.require(*READ)
    row = user.db.execute(
        "SELECT id,sample,revision FROM claims WHERE department_id=%s AND sample->>'id'=%s",
        (user.dep, number),
    ).fetchone()
    if not row:
        user.reject(404)
    return row


@router.get("/claims/{number}", summary="Открыть доступное дело")
def detail(number: str, user: User) -> Row:
    row = find(user, number)
    user.log("Просмотр дела", row["id"])
    return dict(row["sample"], revision=row["revision"])


class Registration(Input):
    name: str = Field(min_length=2, max_length=48, pattern="^[А-Яа-яЁё -]+$")
    specialist: UUID
    time: str = Field(pattern="^([01][0-9]|2[0-3]):[0-5][0-9]$")


@router.post("/claims", summary="Зарегистрировать обращение")
def register(body: Registration, user: User, request: Request) -> Row:
    import hashlib

    from apps.api.documents import REQUIRED, person_in_department, record

    user.require("operator")
    try:
        key = UUID(request.headers.get("idempotency-key", ""))
    except ValueError as exc:
        raise HTTPException(422, "Нужен ключ регистрации Idempotency-Key") from exc
    fingerprint = hashlib.sha256(body.model_dump_json().encode()).digest()
    user.db.execute("SELECT pg_advisory_xact_lock(hashtext(%s))", (str(key),))
    prior = user.db.execute(
        """SELECT r.fingerprint,c.sample,c.revision FROM requests r JOIN claims c ON c.id=r.claim_id
      WHERE actor=%s AND operation='register' AND key=%s""",
        (user.uid, key),
    ).fetchone()
    if prior:
        if prior["fingerprint"] != fingerprint:
            user.reject(409)
        return dict(prior["sample"], revision=prior["revision"])
    person = person_in_department(user, body.specialist)
    sample = dict(
        name=body.name.strip(),
        time=body.time,
        id="ДТП-" + secrets.token_hex(6).upper(),
        day=21,
        docs=0,
        managed=True,
        missing=list(REQUIRED),
        examples=[],
        assigned=person["login"],
        state=0,
        events=[],
    )
    if len(sample["name"]) < 2:
        raise HTTPException(422, "Введите имя заявителя")
    row = user.db.execute(
        "INSERT INTO claims(department_id,assigned_to,due_at,sample) VALUES(%s,%s,%s,%s) RETURNING id,revision",
        (user.dep, body.specialist, "2026-12-21 " + body.time + "+03", Jsonb(sample)),
    ).fetchone()
    assert row
    user.db.execute(
        "INSERT INTO requests VALUES(%s,'register',%s,%s,%s,1)",
        (user.uid, key, fingerprint, row["id"]),
    )
    record(user, row, "Регистрация дела", "claim.created")
    return dict(sample, revision=1)


class Edit(Input):
    revision: int = Field(gt=0)
    action: Literal["edit", "draft", "ready"]
    value: str = Field(max_length=2500, default="")


@router.patch("/claims/{number}", summary="Изменить учебную карточку специалиста")
def correct(number: str, body: Edit, user: User) -> Row:
    user.require("specialist")
    row = find(user, number)
    from apps.api.documents import record

    c: Row = row["sample"]
    old_state = c.get("state")
    text = body.value.strip()
    if c.get("managed") and body.action != "draft":
        raise HTTPException(409, "Нужна новая проверка документов")
    if body.action == "edit" and text and c.get("uncertain") and len(text) <= 120:
        title = c["date"] + " → 15.12.2026"
        c.update(date="15.12.2026", uncertain=False, reason=text)
    elif body.action == "draft" and text and c["docs"] < 3:
        title = "Черновик сохранён"
        c.update(draft=text, state=2)
    elif body.action == "ready" and not c.get("uncertain") and c["docs"] == 3 and c["state"] != 3:
        title = "Готовность подтверждена"
        c["state"] = 3
    else:
        user.reject(409)
    now = datetime.now(UTC)
    c["events"].insert(
        0,
        dict(
            t=title,
            reason=text if body.action == "edit" else "",
            ts=int(now.timestamp() * 1000),
            time=(now + timedelta(hours=3)).strftime("%H:%M"),
        ),
    )
    result = user.db.execute(
        "UPDATE claims SET sample=%s,revision=revision+1 WHERE id=%s AND revision=%s RETURNING revision",
        (Jsonb(c), row["id"], body.revision),
    ).fetchone()
    if not result:
        user.reject(409)
    action = {
        "edit": "Исправление даты",
        "draft": "Сохранение черновика",
        "ready": "Проверка комплекта",
    }[body.action]
    if body.action == "edit" or old_state != c.get("state"):
        record(
            user,
            dict(id=row["id"], revision=result["revision"]),
            action,
            "field.corrected" if body.action == "edit" else "claim.transitioned",
        )
    else:
        user.log(action, row["id"])
    return dict(c, revision=result["revision"])

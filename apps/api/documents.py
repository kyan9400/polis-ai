"""Вложения и назначение ответственного. Изменения сериализуются по делу."""

import asyncio
import hashlib
from datetime import UTC, datetime, timedelta
from typing import Annotated
from uuid import UUID, uuid4

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response
from fastapi import Path as ApiPath
from fastapi.responses import JSONResponse
from psycopg.types.json import Jsonb
from pydantic import Field
from starlette.concurrency import run_in_threadpool

from apps.api.access import Access, Input, Row, User, boundary, find
from apps.api.storage import BUCKET, LIMIT, QUEUE, TYPES, put, scan, storage, validate
from apps.verification import valid

router = APIRouter(prefix="/api/v1", dependencies=[Depends(boundary)])
REQUIRED = ("application", "policy", "damage")
TITLES = ("Заявление о ДТП", "Страховой полис", "Описание повреждений")
Kind = Annotated[str, ApiPath(pattern=r"^(application|policy|damage|extra([1-9]|1[0-7]))$")]
SLOT = asyncio.Semaphore(1)


def title(kind: str) -> str:
    return TITLES[REQUIRED.index(kind)] if kind in REQUIRED else "Приложение " + kind[5:]


def completeness(sample: Row, kinds: set[str]) -> Row:
    base = sample.get("examples", list(REQUIRED[: sample["docs"]]))
    return {"examples": base, "missing": [k for k in REQUIRED if k not in kinds and k not in base]}


def lock(user: Access, number: str) -> Row:
    row = user.db.execute(
        "SELECT id,assigned_to,revision,sample FROM claims WHERE department_id=%s AND sample->>'id'=%s FOR UPDATE",
        (user.dep, number),
    ).fetchone()
    if not row:
        user.reject(404)
    return row


def record(user: Access, row: Row, action: str, topic: str) -> None:
    trace = uuid4()
    user.db.execute(
        "INSERT INTO audit_log(claim_id,revision,actor,action,trace_id) VALUES(%s,%s,%s,%s,%s)",
        (row["id"], row["revision"], user.uid, action, trace),
    )
    user.db.execute(
        "INSERT INTO outbox(claim_id,revision,topic,trace_id) VALUES(%s,%s,%s,%s)",
        (row["id"], row["revision"], topic, trace),
    )
    user.log(action, row["id"])


def bump(user: Access, row: Row, action: str, topic: str) -> None:
    now = datetime.now(UTC)
    row["sample"]["events"].insert(
        0,
        dict(
            t=action,
            author=user.profile["login"],
            reason="",
            time=(now + timedelta(hours=3)).strftime("%H:%M"),
            ts=int(now.timestamp() * 1000),
        ),
    )
    row["revision"] += 1
    user.db.execute(
        "UPDATE claims SET revision=%s,sample=%s,assigned_to=%s WHERE id=%s",
        (row["revision"], Jsonb(row["sample"]), row["assigned_to"], row["id"]),
    )
    record(user, row, action, topic)


def specialists(user: Access) -> list[Row]:
    return user.db.execute(
        """SELECT u.id,u.subject AS login FROM memberships m JOIN users u ON m.user_id=u.id
    WHERE m.department_id=%s AND m.active AND u.enabled AND m.role='specialist' ORDER BY u.subject""",
        (user.dep,),
    ).fetchall()


@router.get("/specialists", summary="Специалисты отдела для назначения")
def available(user: User) -> list[Row]:
    user.require("operator", "lead")
    return specialists(user)


class Assignment(Input):
    specialist: UUID
    revision: int = Field(gt=0)


@router.patch("/claims/{number}/assignment", summary="Переназначить дело внутри отдела")
def assign(number: str, body: Assignment, user: User) -> Row:
    user.require("operator", "lead")
    row = lock(user, number)
    if row["revision"] != body.revision:
        user.reject(409)
    person = person_in_department(user, body.specialist)
    if row["assigned_to"] != body.specialist:
        previous = user.db.execute(
            "SELECT subject FROM users WHERE id=%s", (row["assigned_to"],)
        ).fetchone()
        row["assigned_to"] = body.specialist
        row["sample"]["assigned"] = person["login"]
        bump(
            user,
            row,
            "Назначение: " + (previous or {}).get("subject", "—") + " → " + person["login"],
            "claim.assigned",
        )
    return dict(row["sample"], revision=row["revision"])


def person_in_department(user: Access, uid: UUID) -> Row:
    user.db.execute("SELECT pg_advisory_xact_lock(hashtext(%s))", (str(uid),))
    for person in specialists(user):
        if person["id"] == uid:
            return person
    user.reject(404)


@router.get("/claims/{number}/documents", summary="Комплект, версии и ожидающие проверки файлы")
def documents(number: str, user: User) -> Row:
    row = find(user, number)
    versions = user.db.execute(
        """SELECT d.kind,v.seq,v.bytes,v.mime,v.pages,v.created_at,
         j.status,j.attempts,j.detected,j.methods,j.problem,j.prediction,
         COALESCE((SELECT jsonb_agg(jsonb_build_object('id',f.id,'name',f.name,'value',f.raw_value,
            'reviews',coalesce((SELECT jsonb_agg(jsonb_build_object('value',x.value,'reason',x.reason,'author',u.subject,
                 'time',x.created_at,'revision',x.revision) ORDER BY x.revision DESC)
              FROM corrections x JOIN users u ON u.id=x.actor WHERE x.claim_id=f.claim_id AND x.field_id=f.id
              AND x.revision<=%s),'[]'::jsonb),
            'page',f.page,'fragment',f.fragment,'confidence',f.confidence) ORDER BY f.page,f.name,f.raw_value)
            FROM fields f WHERE (f.claim_id,f.document_id,f.seq)=(v.claim_id,v.document_id,v.seq)), '[]') AS fields
        FROM documents d JOIN versions v ON (d.claim_id,d.id)=(v.claim_id,v.document_id)
        LEFT JOIN jobs j ON (j.claim_id,j.document_id,j.seq)=(v.claim_id,v.document_id,v.seq)
        WHERE d.claim_id=%s ORDER BY d.kind,v.seq DESC""",
        (row["revision"], row["id"]),
    ).fetchall()
    pending = user.db.execute(
        "SELECT kind,created_at FROM quarantine WHERE claim_id=%s", (row["id"],)
    ).fetchall()
    check = user.db.execute(
        """SELECT r.label,c.complete,c.created_at,
      coalesce((SELECT jsonb_agg(f.evidence ORDER BY f.code) FROM findings f WHERE f.claim_id=c.claim_id
        AND f.revision=c.revision AND f.evidence IS NOT NULL),'[]'::jsonb) AS issues
      FROM checks c JOIN rulesets r ON c.ruleset_id=r.id WHERE c.claim_id=%s AND c.revision=%s""",
        (row["id"], row["revision"]),
    ).fetchone()
    if find(user, number)["revision"] != row["revision"]:
        user.reject(409)
    user.log("Просмотр комплекта", row["id"])
    return dict(
        verification=check,
        versions=versions,
        pending=pending,
        revision=row["revision"],
        **completeness(row["sample"], {v["kind"] for v in versions}),
    )


class Review(Input):
    revision: int = Field(gt=0)
    value: str = Field(min_length=1, max_length=64)
    reason: str = Field(min_length=3, max_length=300)


@router.patch(
    "/claims/{number}/fields/{field_id}", summary="Подтвердить или исправить реквизит по оригиналу"
)
def review_field(number: str, field_id: UUID, body: Review, user: User) -> Row:
    user.require("specialist")
    row = lock(user, number)
    if row["assigned_to"] != user.uid:
        user.reject(404)
    if row["revision"] != body.revision:
        user.reject(409)
    entry = user.db.execute(
        """SELECT f.name FROM fields f WHERE f.claim_id=%s AND f.id=%s
      AND NOT EXISTS(SELECT FROM versions v WHERE v.claim_id=f.claim_id
           AND v.document_id=f.document_id AND v.seq>f.seq)""",
        (row["id"], field_id),
    ).fetchone()
    if not entry:
        user.reject(404)
    value = body.value.strip()
    reason = body.reason.strip()
    if len(reason) < 3 or not valid(entry["name"], value):
        raise HTTPException(422, "Укажите корректное значение и причину сверки")
    row["sample"].pop("draft", None)
    bump(user, row, "Сверка реквизита по оригиналу", "field.corrected")
    user.db.execute(
        """INSERT INTO corrections(claim_id,field_id,revision,value,reason,actor)
        VALUES(%s,%s,%s,%s,%s,%s)""",
        (row["id"], field_id, row["revision"], value, reason, user.uid),
    )
    return {"revision": row["revision"]}


def save_upload(
    user: Access, number: str, kind: str, revision: int, data: bytes, mime: str
) -> Response:
    digest = hashlib.sha256(data).hexdigest()
    pages = validate(data, mime)
    row = lock(user, number)
    cid = row["id"]
    existing = user.db.execute(
        """SELECT d.kind,v.seq FROM versions v JOIN documents d ON (d.claim_id,d.id)=(v.claim_id,v.document_id)
    WHERE v.claim_id=%s AND v.sha256=%s""",
        (cid, digest),
    ).fetchone()
    if existing:
        user.log("Повтор файла", cid)
        return JSONResponse({"duplicate": True, **existing})
    if revision != row["revision"]:
        user.reject(409)
    kinds = {
        d["kind"]: d["id"]
        for d in user.db.execute("SELECT kind,id FROM documents WHERE claim_id=%s", (cid,))
    }
    pending = user.db.execute("SELECT * FROM quarantine WHERE claim_id=%s", (cid,)).fetchall()
    old = next((x for x in pending if x["sha256"] == digest), None)
    base = completeness(row["sample"], set(kinds))["examples"]
    if len(set(base) | set(kinds) | {kind}) > 20 or (len(pending) >= 20 and not old):
        raise HTTPException(409, "Достигнут лимит документов или файлов в карантине")
    with storage() as client:
        qkey = old["object_key"] if old else uuid4()
        qversion = old["object_version"] if old else put(client, QUEUE, qkey, data, mime)
        clean = scan(data)
        if clean is None:
            if not old:
                user.db.execute(
                    "INSERT INTO quarantine(claim_id,kind,sha256,object_key,object_version) VALUES(%s,%s,%s,%s,%s)",
                    (cid, kind, digest, qkey, qversion),
                )
            user.log("Файл в карантине", cid)
            return JSONResponse({"pending": True}, status_code=202)
        if clean:
            key = uuid4()
            version = put(client, BUCKET, key, data, mime)
        client.remove_object(QUEUE, str(qkey), version_id=qversion)
        if old:
            user.db.execute("DELETE FROM quarantine WHERE claim_id=%s AND sha256=%s", (cid, digest))
        if not clean:
            user.log("Антивирус отклонил файл", cid)
            return JSONResponse({"detail": "Файл отклонён антивирусом"}, status_code=422)
    docid = kinds.get(kind, uuid4())
    if kind not in kinds:
        user.db.execute(
            "INSERT INTO documents(claim_id,id,kind) VALUES(%s,%s,%s)", (cid, docid, kind)
        )
    out = user.db.execute(
        """INSERT INTO versions(claim_id,document_id,seq,object_key,object_version,sha256,bytes,pages,mime,uploaded_by)
      SELECT %s,%s,coalesce(max(seq),0)+1,%s,%s,%s,%s,%s,%s,%s FROM versions WHERE claim_id=%s AND document_id=%s RETURNING seq""",
        (cid, docid, key, version, digest, len(data), pages, mime, user.uid, cid, docid),
    ).fetchone()
    assert out
    sample = row["sample"]
    sample.update(completeness(sample, set(kinds) | {kind}))
    sample.update(docs=3 - len(sample["missing"]), state=1, managed=True)
    sample.pop("draft", None)
    bump(user, row, title(kind) + " · версия " + str(out["seq"]), "document.accepted")
    return JSONResponse({"seq": out["seq"], "revision": row["revision"]}, status_code=201)


@router.put(
    "/claims/{number}/documents/{kind}",
    summary="Загрузить файл или добавить версию",
    openapi_extra={
        "requestBody": {
            "required": True,
            "content": {t: {"schema": {"type": "string", "format": "binary"}} for t in TYPES},
        }
    },
)
async def upload(
    number: str, kind: Kind, request: Request, user: User, revision: Annotated[int, Query(gt=0)]
) -> Response:
    user.require("operator")
    mime = request.headers.get("content-type", "").split(";")[0]
    if mime not in TYPES:
        raise HTTPException(415, "Поддерживаются PDF, PNG и JPEG")
    if int(request.headers.get("content-length", "0")) > LIMIT:
        raise HTTPException(413, "Файл больше 20 МБ")
    if SLOT.locked():
        raise HTTPException(429, "Идёт проверка другого файла. Повторите загрузку позже")
    async with SLOT:
        await run_in_threadpool(find, user, number)
        data = bytearray()
        try:
            async with asyncio.timeout(45):
                async for part in request.stream():
                    if len(data) + len(part) > LIMIT:
                        raise HTTPException(413, "Файл больше 20 МБ")
                    data.extend(part)
        except TimeoutError as exc:
            raise HTTPException(408, "Время загрузки истекло") from exc
        return await run_in_threadpool(save_upload, user, number, kind, revision, bytes(data), mime)


@router.get(
    "/claims/{number}/documents/{kind}/{seq}",
    summary="Скачать конкретную версию через проверку прав",
)
def download(number: str, kind: Kind, seq: int, user: User) -> Response:
    row = find(user, number)
    v = user.db.execute(
        """SELECT v.* FROM versions v JOIN documents d ON (d.claim_id,d.id)=(v.claim_id,v.document_id)
       WHERE v.claim_id=%s AND d.kind=%s AND v.seq=%s""",
        (row["id"], kind, seq),
    ).fetchone()
    if not v:
        user.reject(404)
    with storage() as client:
        stream = client.get_object(BUCKET, str(v["object_key"]), version_id=v["object_version"])
        try:
            data = stream.read(LIMIT + 1)
        finally:
            stream.close()
            stream.release_conn()
    if len(data) != v["bytes"] or hashlib.sha256(data).hexdigest() != v["sha256"]:
        user.reject(409)
    user.log("Скачивание версии", row["id"])
    return Response(
        data,
        media_type=v["mime"],
        headers={
            "Content-Disposition": f'attachment; filename="{kind}-v{seq}.{TYPES[v["mime"]]}"',
            "X-Content-Type-Options": "nosniff",
            "Cache-Control": "no-store",
            "Content-Security-Policy": "sandbox",
        },
    )

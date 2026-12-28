"""Создание учебных отделов при первом запуске."""

import json
import os
from pathlib import Path

import psycopg
from argon2 import PasswordHasher
from psycopg import sql
from psycopg.types.json import Jsonb

from apps.api.main import secret


def prepare(db: psycopg.Connection[tuple[object, ...]]) -> None:
    db.execute(sql.SQL("ALTER ROLE polis_web PASSWORD {}").format(sql.Literal(secret("web"))))
    db.execute("SET LOCAL search_path=polis,public")
    if os.getenv("POLIS_SEED_DEMO", "1") != "1":
        return
    passwords = json.loads(secret("accounts"))
    samples = json.loads(Path("database/examples.json").read_text(encoding="utf-8"))
    for suffix, name in [("", "Москва · Центр"), ("2", "Москва · Север")]:
        dept = db.execute(
            "INSERT INTO departments(name) VALUES(%s) ON CONFLICT DO NOTHING RETURNING id", (name,)
        ).fetchone()
        if not dept:
            continue
        ids = {}
        for base in [
            "operator",
            "specialist",
            "second",
            "third",
            "lead",
            "expert",
            "auditor",
            "admin",
            "engineer",
        ]:
            login = base + suffix
            result = db.execute(
                "INSERT INTO users(subject,password_hash) VALUES(%s,%s) RETURNING id",
                (login, PasswordHasher().hash(passwords[login])),
            ).fetchone()
            assert result
            ids[base] = result[0]
            role = "specialist" if base in ("second", "third") else base
            db.execute(
                "INSERT INTO memberships(department_id,user_id,role) VALUES(%s,%s,%s)",
                (dept[0], result[0], role),
            )
        for index, c in enumerate(samples):
            if suffix:
                c["id"] = f"ДТП-{101 + index}"
                c["name"] = "Учебный заявитель " + str(index + 1)
            assignee = ids[["specialist", "second", "third"][c["owner"]]]
            result = db.execute(
                "INSERT INTO claims(department_id,assigned_to,due_at,sample) VALUES(%s,%s,%s,%s) RETURNING id",
                (dept[0], assignee, f"2026-12-{c['day']} {c['time']}+03", Jsonb(c)),
            ).fetchone()
            assert result
            if c["state"] == 4:
                db.execute(
                    "UPDATE claims SET state='expert',expert_id=%s,revision=revision+1 WHERE id=%s",
                    (ids["expert"], result[0]),
                )

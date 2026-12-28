"""Постраничное разбиение и единое векторное пространство E5."""

import json
import math
import os
from collections import defaultdict
from typing import Any

import httpx
import psycopg

Row = dict[str, Any]


def passages(lines: list[tuple[int, str, float | None]]) -> list[tuple[int, int, str]]:
    pages: dict[int, list[str]] = defaultdict(list)
    for page, text, _ in lines:
        clean = " ".join(text.replace("\x00", " ").split())
        if clean:
            pages[page].append(clean)
    result = []
    for page, body in pages.items():
        text = "\n".join(body)
        start = 0
        for part in range(64):
            end = min(start + 850, len(text))
            if end < len(text):
                cut = max(text.rfind("\n", start + 500, end), text.rfind(" ", start + 500, end))
                if cut > start:
                    end = cut
            result.append((page, part, text[start:end]))
            if end >= len(text):
                break
            start = end - 96
    return result


def embed(texts: list[str], query: bool = False) -> list[str]:
    if os.getenv("POLIS_E5") != "1":
        return []
    prefix = "query: " if query else "passage: "
    try:
        response = httpx.post(
            "http://encoder:8080/encode",
            json=[prefix + t for t in texts],
            timeout=20,
            trust_env=False,
        )
        vectors = response.raise_for_status().json()
        if not isinstance(vectors, list) or len(vectors) != len(texts):
            return []
        for v in vectors:
            if (
                not isinstance(v, list)
                or len(v) != 384
                or not all(isinstance(x, (float, int)) and math.isfinite(x) for x in v)
                or not 0.99 < math.hypot(*v) < 1.01
            ):
                return []
        return [json.dumps(v, allow_nan=False) for v in vectors]
    except (httpx.HTTPError, ValueError, TypeError, OverflowError):
        return []


def index_batch(db: psycopg.Connection[Row]) -> bool:
    if os.getenv("POLIS_E5") != "1":
        return False
    rows = db.execute("""SELECT claim_id,document_id,seq,page,part,body FROM chunks x
      WHERE embedding IS NULL AND NOT EXISTS(SELECT FROM versions v WHERE
       v.claim_id=x.claim_id AND v.document_id=x.document_id AND v.seq>x.seq)
      ORDER BY claim_id,document_id,seq,page,part LIMIT 4""").fetchall()
    if not rows:
        return False
    vectors = embed([r["body"] for r in rows])
    if not vectors:
        return False
    with db.transaction():
        for r, v in zip(rows, vectors, strict=True):
            db.execute(
                """UPDATE chunks SET embedding=%s::vector WHERE claim_id=%s AND document_id=%s
               AND seq=%s AND page=%s AND part=%s AND embedding IS NULL""",
                (v, r["claim_id"], r["document_id"], r["seq"], r["page"], r["part"]),
            )
    return True

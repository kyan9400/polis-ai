"""Начальная схема. Снимок второго этапа защищён от случайной правки."""

import hashlib
from pathlib import Path

from alembic import op

revision = "0001"
down_revision = None


def upgrade() -> None:
    sql = (Path(__file__).resolve().parents[2] / "schema.sql").read_text(encoding="utf-8")
    if (
        hashlib.sha256(sql.encode()).hexdigest()
        != "286666e705c1d50c7a4c55d9ae4572763b0753ed6e160553a76aba7384e6f087"
    ):
        raise RuntimeError("Начальная схема изменена. Создайте следующую миграцию.")
    op.get_bind().exec_driver_sql(
        sql.split("BEGIN;", 1)[1].rsplit("COMMIT;", 1)[0].replace("%", "%%")
    )


def downgrade() -> None:
    raise RuntimeError("Удаление схемы заблокировано. Восстановите отдельный стенд из копии.")

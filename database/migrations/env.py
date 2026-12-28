"""Миграции выполняются только с живым соединением и блокировкой."""

from alembic import context
from sqlalchemy import URL, create_engine

from apps.api.main import secret

engine = create_engine(
    URL.create(
        "postgresql+psycopg",
        username="postgres",
        password=secret("admin"),
        host="db",
        database="polis",
    )
)
with engine.begin() as conn:
    conn.exec_driver_sql("SET LOCAL lock_timeout='30s'")
    conn.exec_driver_sql("SELECT pg_advisory_xact_lock(930031)")
    context.configure(connection=conn, version_table_schema="public")
    context.run_migrations()

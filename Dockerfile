FROM python:3.12-slim AS deps
COPY requirements.lock /tmp/
RUN pip install --no-cache-dir --require-hashes --only-binary=:all: --prefix=/install -r /tmp/requirements.lock
FROM python:3.12-slim AS api
WORKDIR /app
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
COPY --from=deps /install /usr/local
COPY apps apps
USER 10001:10001
CMD ["uvicorn","apps.api.main:app","--host","0.0.0.0","--port","8000","--no-access-log"]
FROM api AS tools
COPY database database
COPY contracts contracts
COPY checks checks
COPY alembic.ini .
CMD ["python","-m","database.bootstrap"]

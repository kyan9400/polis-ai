FROM python:3.12-slim AS deps
COPY requirements.lock /tmp/
RUN pip install --no-cache-dir --require-hashes --only-binary=:all: --prefix=/install -r /tmp/requirements.lock
FROM python:3.12-slim AS base-files
COPY infrastructure/runtime.py /runtime.py
RUN python /runtime.py
FROM scratch AS base
COPY --from=base-files /runtime /
ENV PATH=/usr/local/bin:/usr/bin:/bin LANG=C.UTF-8
FROM base AS api
WORKDIR /app
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
COPY --from=deps /install /usr/local
COPY apps apps
USER 10001:10001
RUN ["python","-c","import psycopg, confluent_kafka, minio, PIL, fastapi, zlib"]
CMD ["uvicorn","apps.api.main:app","--host","0.0.0.0","--port","8000","--no-access-log"]
FROM api AS tools
COPY database database
COPY contracts contracts
COPY checks checks
COPY alembic.ini .
CMD ["python","-m","database.bootstrap"]

# В OCR и резервном копировании нет клиента Kafka. Остальные версии и хеши общие с API.
FROM python:3.12-alpine3.24@sha256:c5ba3deef00c7758561a0f03c26f44f10589263d40e732b8748e0d1f38f6dd89 AS auxiliary
COPY requirements.lock /tmp/
RUN addgroup -g 10001 polis && adduser -D -H -u 10001 -G polis polis && apk upgrade --no-cache
RUN awk '/^[^[:space:]]/ {skip=($0 ~ /^confluent-kafka==/)} !skip' /tmp/requirements.lock > /tmp/aux.lock \
 && pip install --no-cache-dir --require-hashes --only-binary=:all: -r /tmp/aux.lock \
 && pip check
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 HOME=/tmp
WORKDIR /app

FROM auxiliary AS worker
RUN apk add --no-cache --upgrade tesseract-ocr tesseract-ocr-data-eng tesseract-ocr-data-rus poppler-utils
ENV OMP_THREAD_LIMIT=1
COPY apps apps
USER 10001:10001
RUN tesseract --list-langs | grep -qx rus && pdftotext -v && python -c "import apps.worker"
CMD ["python","-m","apps.worker"]

FROM restic/restic:0.20.0@sha256:93999df80d4ac6cb148e82d2ef1fe6a81996f17ff535e772723538211b31555a AS restic
FROM auxiliary AS recovery
RUN apk add --no-cache --upgrade postgresql17-client
COPY --from=restic /usr/bin/restic /usr/local/bin/restic
COPY apps apps
USER 10001:10001
RUN pg_dump --version && pg_restore --version && restic version && python -c "import apps.recovery"
ENTRYPOINT ["python","-m","apps.recovery"]
CMD ["backup"]

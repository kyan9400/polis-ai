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

FROM python:3.12-slim AS ocr-runtime
RUN sed -i 's|http://deb.debian.org|https://deb.debian.org|g' /etc/apt/sources.list.d/debian.sources \
 && apt-get -o Acquire::Retries=3 update \
 && apt-get install -y --no-install-recommends poppler-utils tesseract-ocr tesseract-ocr-rus tesseract-ocr-eng \
 && rm -rf /var/lib/apt/lists/*

FROM ocr-runtime AS ocr-files
COPY infrastructure/runtime.py /runtime.py
RUN python /runtime.py tesseract-ocr poppler-utils
FROM scratch AS worker
COPY --from=ocr-files /runtime /
ENV PATH=/usr/local/bin:/usr/bin:/bin LANG=C.UTF-8
WORKDIR /app
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 OMP_THREAD_LIMIT=1
COPY --from=deps /install /usr/local
COPY apps apps
USER 10001:10001
RUN ["tesseract","--list-langs"]
RUN ["pdftotext","-v"]
CMD ["python","-m","apps.worker"]

FROM restic/restic:0.18.0@sha256:4cf4a61ef9786f4de53e9de8c8f5c040f33830eb0a10bf3d614410ee2fcb6120 AS restic
FROM python:3.12-slim AS pg-files
RUN sed -i 's|http://deb.debian.org|https://deb.debian.org|g' /etc/apt/sources.list.d/debian.sources \
 && apt-get -o Acquire::Retries=3 update \
 && apt-get install -y --no-install-recommends postgresql-client-17
COPY infrastructure/runtime.py /runtime.py
RUN python /runtime.py postgresql-client-17
FROM scratch AS recovery
COPY --from=pg-files /runtime /
COPY --from=deps /install /usr/local
COPY --from=restic /usr/bin/restic /usr/local/bin/restic
ENV PATH=/usr/lib/postgresql/17/bin:/usr/local/bin:/usr/bin LANG=C.UTF-8 PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 HOME=/tmp
WORKDIR /app
COPY apps apps
USER 10001:10001
RUN ["pg_dump","--version"]
RUN ["pg_restore","--version"]
RUN ["restic","version"]
ENTRYPOINT ["python","-m","apps.recovery"]
CMD ["backup"]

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

FROM python:3.12-slim AS ocr-runtime
RUN sed -i 's|http://deb.debian.org|https://deb.debian.org|g' /etc/apt/sources.list.d/debian.sources \
 && apt-get -o Acquire::Retries=3 update \
 && apt-get install -y --no-install-recommends poppler-utils tesseract-ocr tesseract-ocr-rus tesseract-ocr-eng \
 && rm -rf /var/lib/apt/lists/*

FROM ocr-runtime AS worker
WORKDIR /app
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 OMP_THREAD_LIMIT=1
COPY --from=deps /install /usr/local
COPY apps apps
USER 10001:10001
CMD ["python","-m","apps.worker"]

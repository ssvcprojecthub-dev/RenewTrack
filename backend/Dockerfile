# syntax=docker/dockerfile:1.7
# One image runs three processes: api, worker, beat (ADR-0001).

FROM python:3.11-slim AS base
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1
WORKDIR /app

# Pinned, reproducible dependency layer (requirements.txt is generated from pyproject.toml).
FROM base AS deps
COPY requirements.txt ./
RUN pip install --prefix=/install -r requirements.txt

FROM base AS dev
COPY --from=deps /install /usr/local
COPY requirements-dev.txt ./
RUN pip install -r requirements-dev.txt
COPY . .
RUN pip install --no-deps -e .
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000", "--reload"]

FROM base AS runtime
RUN groupadd -r app && useradd -r -g app -d /app app
COPY --from=deps /install /usr/local
COPY --chown=app:app app ./app
COPY --chown=app:app alembic ./alembic
COPY --chown=app:app alembic.ini ./
USER app
EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=3s --retries=3 \
  CMD python -c "import urllib.request,sys; sys.exit(0 if urllib.request.urlopen('http://127.0.0.1:8000/api/v1/health').status==200 else 1)"
CMD ["gunicorn", "app.main:app", "-k", "uvicorn.workers.UvicornWorker", "-w", "3", "-b", "0.0.0.0:8000", "--access-logfile", "-"]

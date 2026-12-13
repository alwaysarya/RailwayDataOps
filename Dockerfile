# syntax=docker/dockerfile:1
#
# RailGuard backend image: multi-stage build.
#
# The builder stage compiles/installs the Python dependencies into an isolated
# virtualenv. The runtime stage copies only that virtualenv plus the files the
# application actually reads at runtime, and drops every compiler and JDK.
# Hadoop/Java are deliberately absent: the container reports Hadoop as
# unavailable and uses the local pandas engine (see DEPLOYMENT.md).

ARG PYTHON_VERSION=3.12-slim-trixie@sha256:5b5fe805d367f8f5a359ded6ab2652b7f9a206453ee6ee789c0045ba6ec15016

FROM python:${PYTHON_VERSION} AS builder

ENV PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1 \
    PYTHONDONTWRITEBYTECODE=1

# Build toolchain for any dependency that has no manylinux wheel for this
# platform. It never reaches the runtime stage.
RUN apt-get update \
    && apt-get install -y --no-install-recommends \
        build-essential \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /build

COPY requirements.txt ./
RUN python -m venv /opt/venv \
    && /opt/venv/bin/pip install --upgrade 'pip>=26.3' 'setuptools>=84.1.0' wheel \
    && /opt/venv/bin/pip install --upgrade-strategy eager -r requirements.txt \
    && /opt/venv/bin/pip check \
    && /opt/venv/bin/pip uninstall -y pip setuptools wheel

FROM python:${PYTHON_VERSION} AS runtime

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PYTHONPATH=/app \
    PATH=/opt/venv/bin:$PATH

# Runtime shared libraries for the binary wheels (OpenMP for numpy/pandas and
# FreeType for reportlab). No compiler, no shell toolchain, no JDK.
RUN apt-get update \
    && apt-get upgrade -y --no-install-recommends \
    && apt-get install -y --no-install-recommends \
        libgomp1 \
        libfreetype6 \
    && apt-get clean \
    && rm -rf /var/lib/apt/lists/* /var/cache/apt/archives/* \
    && groupadd --system --gid 10001 appuser \
    && useradd --system --uid 10001 --gid appuser \
        --no-create-home --home-dir /app --shell /usr/sbin/nologin appuser

WORKDIR /app

COPY --from=builder /opt/venv /opt/venv

# Explicit runtime surface only. Everything else (tests, docs, frontend source,
# local .env files, data directories) stays out of the backend image.
COPY --chown=appuser:appuser backend ./backend
COPY --chown=appuser:appuser configs ./configs
COPY --chown=appuser:appuser data_engine ./data_engine
COPY --chown=appuser:appuser scripts ./scripts
COPY --chown=appuser:appuser static ./static
COPY --chown=appuser:appuser templates ./templates

# Writable state lives in named volumes mounted over these directories; create
# the mount points with the runtime user as owner so a fresh volume inherits it.
RUN mkdir -p storage/raw storage/processed storage/quarantine storage/interim \
        storage/metadata artifacts/reports artifacts/exports database logs \
    && chown -R appuser:appuser \
        /app/storage /app/artifacts /app/database /app/logs

USER appuser

EXPOSE 5000

# Readiness is checked by Compose (`/ready`); this is the image-level liveness
# probe and only proves the process answers HTTP.
HEALTHCHECK --interval=30s --timeout=5s --start-period=15s --retries=3 \
    CMD python -c "import sys,urllib.request; sys.exit(0 if urllib.request.urlopen('http://127.0.0.1:5000/health', timeout=3).status == 200 else 1)"

# Waitress, never the Flask development server. The profile defaults to
# production and can be set to staging with RAILGUARD_PROFILE=staging.
CMD ["python", "scripts/start_production.py", "--host", "0.0.0.0", "--port", "5000"]

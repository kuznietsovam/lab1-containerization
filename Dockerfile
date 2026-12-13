# syntax=docker/dockerfile:1
# ---------- stage 1: build (dependencies + tests live only here) ----------
FROM python:3.12-slim AS build
ENV PIP_DISABLE_PIP_VERSION_CHECK=1 PIP_NO_CACHE_DIR=1
WORKDIR /src
RUN python -m venv /opt/venv
ENV PATH="/opt/venv/bin:$PATH"
# dependency layer is cached until requirements change
COPY requirements.txt requirements-dev.txt ./
RUN pip install -r requirements-dev.txt
COPY uptimewatch ./uptimewatch
COPY tests ./tests
COPY uptimectl.py pytest.ini ./
# the image is NOT built if the unit tests fail
RUN python -m pytest -q
# ship only runtime dependencies: rebuild a clean venv without pytest
RUN python -m venv /opt/runtime && /opt/runtime/bin/pip install -r requirements.txt

# ---------- stage 2: runtime (no pip cache, no tests, non-root) ----------
FROM python:3.12-slim
ARG VERSION=dev
RUN useradd --uid 10001 --create-home --shell /usr/sbin/nologin app \
 && mkdir -p /data /var/log/uptime /app \
 && chown -R app:app /data /var/log/uptime
COPY --from=build /opt/runtime /opt/runtime
WORKDIR /app
COPY --chown=app:app uptimewatch ./uptimewatch
COPY --chown=app:app uptimectl.py ./
ENV PATH="/opt/runtime/bin:$PATH" \
    PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1 \
    APP_VERSION=${VERSION} PORT=8080 \
    DB_DRIVER=sqlite SQLITE_PATH=/data/uptime.db LOG_FILE=/var/log/uptime/uptimewatch.log
USER 10001
# state lives in volumes, not in the container layer
VOLUME ["/data", "/var/log/uptime"]
EXPOSE 8080
HEALTHCHECK --interval=10s --timeout=3s --start-period=8s --retries=3 \
  CMD ["python", "-m", "uptimewatch", "--healthcheck"]
# one worker + threads: the background checker thread must exist exactly once
CMD ["gunicorn", "--bind", "0.0.0.0:8080", "--workers", "1", "--threads", "8", "--timeout", "60", "uptimewatch:create_app()"]

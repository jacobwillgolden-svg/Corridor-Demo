# syntax=docker/dockerfile:1

FROM node:22-bookworm AS frontend
WORKDIR /src
COPY frontend/package.json frontend/package-lock.json ./frontend/
RUN cd frontend && npm ci
COPY frontend ./frontend
COPY design/break/*.webp ./design/break/
RUN cd frontend && npm run build

FROM python:3.14-slim-bookworm
WORKDIR /app
RUN apt-get update && apt-get install -y --no-install-recommends git ca-certificates \
    && rm -rf /var/lib/apt/lists/*
RUN git clone --filter=blob:none https://github.com/NousResearch/hermes-agent /opt/hermes \
    && cd /opt/hermes \
    && git fetch --depth 1 origin 364f6582025d4c9c85690e1030924699f175b02d \
    && git checkout 364f6582025d4c9c85690e1030924699f175b02d
# Hermes pins packages that only its own lock file reconciles, so pip can't install it: use uv, as Hermes does.
# The server needs nothing more: FastAPI, uvicorn, websockets and python-dotenv are among Hermes' own packages.
RUN pip install --no-cache-dir uv==0.12.17 \
    && cd /opt/hermes && uv sync --frozen --no-dev --no-install-project --no-cache --python /usr/local/bin/python \
    && rm -rf /opt/hermes/.git
# Tracing: the Langfuse SDK on top, without touching Hermes' own versions. It isn't loaded unless its keys are set.
COPY backend/requirements-tracing.txt /tmp/requirements-tracing.txt
RUN uv pip install --no-cache --no-deps --python /opt/hermes/.venv/bin/python -r /tmp/requirements-tracing.txt
ENV PATH=/opt/hermes/.venv/bin:$PATH
# Compiled once, here. Each new container would do it again before its first answer, and that takes ten seconds: the image comes without.
RUN python -m compileall -qq -j 0 --invalidation-mode unchecked-hash -x '/(tests|evals)/' /usr/local/lib/python3.14 /opt/hermes || true
COPY backend ./backend
RUN python -m compileall -q --invalidation-mode unchecked-hash backend
COPY --from=frontend /src/frontend/dist ./frontend/dist
ENV HERMES_SRC=/opt/hermes
ENV HERMES_HOME=/data/hermes
ENV DATABASE_PATH=/data/corridor.db
ENV FRONTEND_DIST=/app/frontend/dist
ENV PYTHONPATH=/app/backend:/opt/hermes
EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=5s --start-period=40s --retries=3 \
    CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:%s/api/health' % (__import__('os').environ.get('PORT') or '8000'))"
CMD ["sh", "-c", "python -m uvicorn app.door:app --app-dir backend --host 0.0.0.0 --port ${PORT:-8000} --no-server-header --ws-max-size 262144 --ws-per-message-deflate false --proxy-headers --forwarded-allow-ips='*'"]

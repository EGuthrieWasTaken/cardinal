# syntax=docker/dockerfile:1

# The Python base image; override it to build from a mirror.
ARG PYTHON_IMAGE=python:3.12-slim

# Stage 1: build the wheel. setup.py bundles the player and the lesson schema into it.
FROM ${PYTHON_IMAGE} AS wheel
WORKDIR /src
COPY pyproject.toml setup.py MANIFEST.in README.md LICENSE ./
COPY src ./src
COPY web ./web
COPY schema ./schema
RUN pip wheel . --no-deps --wheel-dir /wheels

# Stage 2: the service, as an unprivileged user, with all state in the /data volume.
FROM ${PYTHON_IMAGE}

LABEL org.opencontainers.image.title="cardinal" \
      org.opencontainers.image.description="Interactive card lessons: the study server and player" \
      org.opencontainers.image.licenses="GPL-3.0-only"

# Listening beyond loopback is what a container needs, so an access mode (CARDINAL_TOKEN, or
# CARDINAL_TRUST_PROXY with its settings) is required: without one cardinal refuses to start.
ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1 \
    CARDINAL_HOST=0.0.0.0 \
    CARDINAL_PORT=8765 \
    CARDINAL_DATA_DIR=/data

RUN useradd --system --uid 10001 --no-create-home --shell /usr/sbin/nologin cardinal \
 && mkdir /data \
 && chown cardinal:cardinal /data

COPY --from=wheel /wheels /wheels
RUN pip install /wheels/cardinal-*.whl && rm -rf /wheels

USER cardinal
WORKDIR /data
VOLUME /data
EXPOSE 8765

# /healthz needs no credentials in any access mode.
HEALTHCHECK --interval=30s --timeout=5s --start-period=20s --retries=3 \
  CMD python -c "import os, urllib.request; urllib.request.urlopen('http://127.0.0.1:%s/healthz' % os.environ['CARDINAL_PORT'], timeout=3)"

CMD ["cardinal", "serve"]

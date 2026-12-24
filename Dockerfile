# syntax=docker/dockerfile:1

# --- Stage 1: Builder ---
FROM python:3.11-slim AS builder

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1

WORKDIR /build

RUN apt-get update && apt-get install -y --no-install-recommends \
    build-essential \
    libpq-dev \
    && rm -rf /var/lib/apt/lists/*

# Install CPU-only PyTorch first to avoid pulling ~5.5 GB of CUDA/NVIDIA/Triton libs
RUN pip install --prefix=/install --no-compile \
    --index-url https://download.pytorch.org/whl/cpu \
    torch

# Install project dependencies separately from app/ source for better layer caching
COPY pyproject.toml ./
RUN python -c "import tomllib; deps = tomllib.load(open('pyproject.toml', 'rb'))['project']['dependencies']; open('requirements.txt', 'w').write('\n'.join(deps))" \
    && pip install --prefix=/install --no-compile \
    --extra-index-url https://download.pytorch.org/whl/cpu \
    -r requirements.txt \
    && PYTHONPATH=/install/lib/python3.11/site-packages python -c "import uvicorn.main, fastapi, torch, sentence_transformers, faster_whisper, langgraph, psycopg"

# Install local package metadata without re-resolving dependencies
COPY README.md ./
COPY app/ ./app/
RUN pip install --prefix=/install --no-compile --no-deps .

# --- Stage 2: Runtime ---
FROM python:3.11-slim AS runtime

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PYTHONPATH=/app \
    HF_HOME=/home/maintidoc/.cache/huggingface \
    HF_HUB_DISABLE_TELEMETRY=1

WORKDIR /app

RUN apt-get update && apt-get install -y --no-install-recommends \
    libpq5 \
    curl \
    && rm -rf /var/lib/apt/lists/* \
    && groupadd --gid 10001 maintidoc \
    && useradd --uid 10001 --gid 10001 --shell /bin/false --create-home maintidoc

COPY --from=builder /install /usr/local
COPY --chown=maintidoc:maintidoc app/ ./app/
COPY --chown=maintidoc:maintidoc mcp_server/ ./mcp_server/
COPY --chown=maintidoc:maintidoc prompts/ ./prompts/
COPY --chown=maintidoc:maintidoc db/ ./db/
COPY --chown=maintidoc:maintidoc scripts/ ./scripts/
COPY --chown=maintidoc:maintidoc data/raw/ ./data/raw/
COPY --chown=maintidoc:maintidoc data/processed/ ./data/processed/

RUN mkdir -p /app/logs /app/data/processed/images /home/maintidoc/.cache/huggingface \
    && chown -R maintidoc:maintidoc /app/logs /app/data /home/maintidoc/.cache

USER maintidoc

EXPOSE 8000

STOPSIGNAL SIGTERM

HEALTHCHECK --interval=30s --timeout=5s --start-period=15s --retries=3 \
    CMD curl -fsS http://127.0.0.1:8000/health || exit 1

CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]

# =============================================================================
# FinDecode container images (CPU only). One file, two targets:
#   docker build --target backend  -t findecode-api .
#   docker build --target frontend -t findecode-web .
# docker-compose.yml builds both.
#
# Models (~4 GB of BGE weights) and the Qdrant index are NOT baked into the
# image: they are mounted as volumes (./models, ./qdrant_db), so the image
# stays small and rebuilding it never re-downloads models.
# =============================================================================

# -----------------------------------------------------------------------------
# Backend: FastAPI + uvicorn
# -----------------------------------------------------------------------------
FROM python:3.10-slim AS backend

# uv installs exactly what uv.lock says (same resolver as local dev), and is
# much faster than pip. Copied as a single static binary from its official image.
COPY --from=ghcr.io/astral-sh/uv:0.12.18 /uv /usr/local/bin/uv

# UV_PROJECT_ENVIRONMENT: venv outside /app, so a bind mount of /app can't hide it.
# UV_PYTHON_DOWNLOADS=never: use the image's Python 3.10, never fetch another.
# HF_HOME: Hugging Face cache lives on the mounted models volume.
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    UV_PROJECT_ENVIRONMENT=/opt/venv \
    UV_PYTHON_DOWNLOADS=never \
    UV_COMPILE_BYTECODE=1 \
    UV_NO_CACHE=1 \
    PATH="/opt/venv/bin:$PATH" \
    HF_HOME=/app/models/hf

WORKDIR /app

# Dependencies first, in their own layer: code edits don't invalidate it.
# --frozen: fail if uv.lock is out of date; --no-dev: no pytest/ruff/fpdf2.
# torch comes from the PyTorch CPU index (see pyproject.toml).
COPY pyproject.toml uv.lock .python-version ./
RUN uv sync --frozen --no-dev --no-install-project

COPY . .

# Non-root user. The writable paths (models, index, uploads) are owned by it;
# when bind-mounting host folders on Linux, they must be writable by uid 1000.
RUN useradd --create-home --uid 1000 app \
    && mkdir -p models/hf qdrant_db backend/uploads/session_documents \
    && chown -R app:app models qdrant_db backend/uploads
USER app

EXPOSE 8000

# No curl in the slim image, so use Python. /api/health returns 503 when Qdrant
# is unavailable, which urlopen raises as an error -> unhealthy.
HEALTHCHECK --interval=30s --timeout=10s --start-period=60s --retries=3 \
    CMD python -c "import urllib.request; urllib.request.urlopen('http://localhost:8000/api/health', timeout=8)"

# One worker on purpose: embedded Qdrant takes a file lock on qdrant_db, so a
# second process could not open the index.
CMD ["uvicorn", "backend.main:app", "--host", "0.0.0.0", "--port", "8000"]


# -----------------------------------------------------------------------------
# Frontend: build the Vite app, serve the static files with nginx
# -----------------------------------------------------------------------------
FROM node:20-alpine AS frontend-build
WORKDIR /web
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci
COPY frontend/ ./
# Vite inlines this at build time. The browser calls the API, so it must be a
# URL reachable from the user's machine, not the compose service name.
ARG VITE_API_BASE_URL=http://localhost:8000
ENV VITE_API_BASE_URL=$VITE_API_BASE_URL
RUN npm run build

FROM nginx:1.27-alpine AS frontend
COPY --from=frontend-build /web/dist /usr/share/nginx/html
EXPOSE 80

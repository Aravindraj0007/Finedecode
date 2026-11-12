# =============================================================================
# FinDecode - FastAPI Application Entry Point
# =============================================================================
# This module initializes and configures the FastAPI application for FinDecode.
# It is responsible for:
#
#   1. Creating the FastAPI app instance with metadata (title, description).
#   2. Configuring CORS middleware to allow React frontend requests.
#   3. Including API routers from the api/ package (chat, upload, health).
#   4. Deleting expired uploads at startup (lifespan).
#   5. Providing the startup entry point for Uvicorn.
#
# Architecture Note:
#   The frontend is a separate React + Vite application (in frontend/).
#   It communicates with this backend via REST API calls.
#   Static file serving is NOT needed here — the React app has its own
#   dev server (Vite) during development and is separately deployed
#   in production.
#
# Run the application:
#   uvicorn backend.main:app --host 0.0.0.0 --port 8000 --reload
# =============================================================================

import asyncio
import logging
import os
import re
import sys
import time
import uuid
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

# -------------------------------------------------------------------------
# Add the project root to sys.path so that top-level modules (e.g., config)
# can be imported from anywhere within the backend package.
# -------------------------------------------------------------------------
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from backend.utils.logger import configure_logging, request_id_var
from config import settings

# Configure JSON logging before the routers are imported so every backend
# module's INFO logs reach stdout under uvicorn.
configure_logging()

from backend.api.chat import router as chat_router
from backend.api.health import router as health_router
from backend.api.upload import cleanup_old_uploads, content_length_too_large, too_large_detail
from backend.api.upload import router as upload_router

logger = logging.getLogger(__name__)

# Accept a caller-supplied X-Request-ID only if it is short and plain, so it
# cannot be used to inject odd content into logs or response headers.
_REQUEST_ID_PATTERN = re.compile(r"[A-Za-z0-9._-]{1,64}")


@asynccontextmanager
async def lifespan(_app: FastAPI):
    """Startup: delete uploads (files and vectors) past their retention period."""
    try:
        await asyncio.to_thread(cleanup_old_uploads)
    except Exception:  # noqa: BLE001 - cleanup must never stop the API starting
        logger.exception("[startup] upload cleanup failed")
    yield


# ---------------------------------------------------------------------------
# 1. Create FastAPI Application
# ---------------------------------------------------------------------------
# The FastAPI instance is configured with metadata that appears in the
# auto-generated OpenAPI documentation at /docs.
# ---------------------------------------------------------------------------
app = FastAPI(
    title="FinDecode API",
    description=(
        "Banking knowledge assistant over official Indian bank and RBI documents. "
        "Retrieval-augmented generation: parent-child retrieval in Qdrant, "
        "cross-encoder reranking, and answers whose citations are checked word-for-word "
        "against the retrieved text. Optional LangGraph agent mode (AGENT_MODE). "
        "English, Hindi and Tamil via Sarvam AI; PDF uploads."
    ),
    version="2.0.0",
    lifespan=lifespan,
)


# ---------------------------------------------------------------------------
# 2. Configure CORS Middleware
# ---------------------------------------------------------------------------
# Cross-Origin Resource Sharing (CORS) is required to allow the React
# frontend (running on a different port during development, e.g., :5173)
# to make API requests to this FastAPI backend (running on :8000).
# In production, restrict `allow_origins` to the specific frontend URL.
# ---------------------------------------------------------------------------
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.CORS_ORIGINS,
    # Vite selects the next open port (for example 5174) when 5173 is busy.
    # Permit only loopback origins on arbitrary development ports.
    allow_origin_regex=r"https?://(localhost|127\.0\.0\.1)(:\d+)?$",
    allow_credentials=False,
    # Let the browser read the request id so users can quote it when reporting a problem.
    expose_headers=["X-Request-ID"],
    allow_methods=["*"],
    allow_headers=["*"],
)


# ---------------------------------------------------------------------------
# 2a. Upload size guard
# ---------------------------------------------------------------------------
# Refuse an oversized upload from its Content-Length header, before the body
# is read. Defined before the request-ID middleware so that one stays the
# outermost layer and still logs and tags this response.
# ---------------------------------------------------------------------------
@app.middleware("http")
async def upload_size_guard(request: Request, call_next):
    if (request.method == "POST" and request.url.path == "/api/upload/document"
            and content_length_too_large(request.headers.get("content-length"))):
        return JSONResponse(status_code=413, content={"detail": too_large_detail()})
    return await call_next(request)


# ---------------------------------------------------------------------------
# 2b. Request ID + access logging middleware
# ---------------------------------------------------------------------------
# Every request gets an ID (the caller's X-Request-ID, or a new uuid4 hex).
# It is stored in a context variable so all log lines for the request carry
# it, logged with method/path/status/duration, and echoed in the response.
# ---------------------------------------------------------------------------
@app.middleware("http")
async def request_context_middleware(request: Request, call_next):
    incoming = request.headers.get("X-Request-ID", "")
    request_id = incoming if _REQUEST_ID_PATTERN.fullmatch(incoming) else uuid.uuid4().hex
    token = request_id_var.set(request_id)
    started = time.perf_counter()
    status_code = 500  # reported if the handler raises an unhandled error
    try:
        response = await call_next(request)
        status_code = response.status_code
        response.headers["X-Request-ID"] = request_id
        return response
    finally:
        logger.info(
            "request completed",
            extra={
                "method": request.method,
                "path": request.url.path,
                "status": status_code,
                "duration_ms": round((time.perf_counter() - started) * 1000, 1),
            },
        )
        request_id_var.reset(token)


# ---------------------------------------------------------------------------
# 3. Include API Routers
# ---------------------------------------------------------------------------
# Each router handles a specific group of endpoints:
#   - /api/chat    : Chat query endpoints (general + document-specific)
#   - /api/upload  : PDF upload and delete endpoints
#   - /api/health  : Health check endpoint
# ---------------------------------------------------------------------------
app.include_router(chat_router, prefix="/api/chat", tags=["Chat"])
app.include_router(upload_router, prefix="/api/upload", tags=["Upload"])
app.include_router(health_router, prefix="/api/health", tags=["Health"])


# ---------------------------------------------------------------------------
# 4. Root Endpoint
# ---------------------------------------------------------------------------
# A simple root endpoint that confirms the API is running.
# ---------------------------------------------------------------------------
@app.get("/", tags=["Root"])
async def root():
    """Root endpoint — confirms the FinDecode API is running."""
    return {
        "application": "FinDecode",
        "status": "running",
        "version": "2.0.0",
        "docs": "/docs",
    }


# ---------------------------------------------------------------------------
# 5. Application Startup (Uvicorn Entry Point)
# ---------------------------------------------------------------------------
# When this file is executed directly, it starts the Uvicorn ASGI server
# with the configuration values from the settings.
# ---------------------------------------------------------------------------
if __name__ == "__main__":
    import uvicorn

    uvicorn.run(
        "backend.main:app",
        host=settings.APP_HOST,
        port=settings.APP_PORT,
        reload=settings.APP_DEBUG,
    )

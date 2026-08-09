# =============================================================================
# FinDecode - FastAPI Application Entry Point
# =============================================================================
# This module initializes and configures the FastAPI application for FinDecode.
# It is responsible for:
#
#   1. Creating the FastAPI app instance with metadata (title, description).
#   2. Configuring CORS middleware to allow React frontend requests.
#   3. Including API routers from the api/ package (chat, upload, health).
#   4. Providing the startup entry point for Uvicorn.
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

import sys
import os

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

# -------------------------------------------------------------------------
# Add the project root to sys.path so that top-level modules (e.g., config)
# can be imported from anywhere within the backend package.
# -------------------------------------------------------------------------
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from config import settings
from backend.api.chat import router as chat_router
from backend.api.compare import router as compare_router
from backend.api.upload import router as upload_router
from backend.api.health import router as health_router


# ---------------------------------------------------------------------------
# 1. Create FastAPI Application
# ---------------------------------------------------------------------------
# The FastAPI instance is configured with metadata that appears in the
# auto-generated OpenAPI documentation at /docs.
# ---------------------------------------------------------------------------
app = FastAPI(
    title="FinDecode API",
    description=(
        "Agentic AI-powered Banking Knowledge Assistant. "
        "Answers customer queries using official banking documents "
        "through a Retrieval-Augmented Generation (RAG) pipeline "
        "with parent-child retrieval and Llama-3.3-70b-versatile."
    ),
    version="2.0.0",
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
    allow_methods=["*"],
    allow_headers=["*"],
)


# ---------------------------------------------------------------------------
# 3. Include API Routers
# ---------------------------------------------------------------------------
# Each router handles a specific group of endpoints:
#   - /api/chat    : Chat query endpoints (general + document-specific)
#   - /api/upload  : File upload endpoints (PDF, DOCX, images, text)
#   - /api/health  : Health check endpoint
# ---------------------------------------------------------------------------
app.include_router(chat_router, prefix="/api/chat", tags=["Chat"])
app.include_router(compare_router, prefix="/api/compare", tags=["Synthetic comparison demo"])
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

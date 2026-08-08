# =============================================================================
# FinDecode - Health Check API Router
# =============================================================================
# This module defines the health check endpoint for monitoring the
# application's status. It verifies that critical components are
# operational:
#
#   - FastAPI server is responsive
#   - Qdrant vector database is accessible
#   - Embedding model is loaded (BAAI/bge-m3)
#   - LLM API endpoint is reachable (Llama-3.3-70b-versatile)
#
# Endpoints:
#   GET /api/health : Returns the health status of the application.
# =============================================================================

from fastapi import APIRouter


# ---------------------------------------------------------------------------
# Create the router instance for health check endpoints.
# ---------------------------------------------------------------------------
router = APIRouter()


# ---------------------------------------------------------------------------
# GET /api/health
# ---------------------------------------------------------------------------
# Returns the overall health status of the FinDecode application.
#
# Response:
#   - status (str)         : "healthy" or "degraded"
#   - components (dict)    : Health status of individual components
#       - api (str)        : "ok"
#       - qdrant (str)     : "ok" or "unavailable"
#       - embedding (str)  : "ok" or "unavailable"
#       - llm_api (str)    : "ok" or "unavailable"
# ---------------------------------------------------------------------------
@router.get("/")
async def health_check():
    """
    Check the health of the FinDecode application and its components.

    Returns the operational status of:
        - API server (always "ok" if this endpoint responds)
        - Qdrant vector database connection
        - BAAI/bge-m3 embedding model availability
        - Llama-3.3-70b-versatile API endpoint reachability

    TODO: Implement actual health checks for each component.
    """
    # TODO: Check Qdrant connection
    # TODO: Check embedding model status
    # TODO: Check Llama API endpoint reachability
    return {
        "status": "healthy",
        "components": {
            "api": "ok",
            "qdrant": "ok",          # TODO: Implement actual check
            "embedding": "ok",       # TODO: Implement actual check
            "llm_api": "ok",         # TODO: Implement actual check
        },
    }

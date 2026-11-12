# =============================================================================
# FinDecode - Health Check API Router
# =============================================================================
# GET /api/health             cheap checks, safe to poll
# GET /api/health?deep=true   additionally makes a 1-token LLM call
#
# Components:
#   - qdrant    : client can list collections; bank collection exists and its
#                 points_count.  If Qdrant is unavailable the endpoint returns
#                 HTTP 503 with status "degraded".
#   - embedding : "loaded" / "not_loaded"  (never loads the model)
#   - reranker  : "loaded" / "not_loaded" / "failed"  (never loads the model)
#   - llm       : whether an API key is configured, and the model name
#
# The endpoint never raises: every check catches its own errors.
# It is a plain `def`, so FastAPI runs the blocking checks in a worker thread.
# =============================================================================

from __future__ import annotations

import logging
import sys
from typing import Any

from fastapi import APIRouter, Query
from fastapi.responses import JSONResponse

from backend.generation import llm_client
from config import settings

logger = logging.getLogger(__name__)
router = APIRouter()


def _check_qdrant() -> dict[str, Any]:
    """List collections and report on the bank collection."""
    collection = settings.QDRANT_BANK_COLLECTION
    try:
        from backend.retrieval.qdrant_store import get_qdrant_client

        client = get_qdrant_client()
        names = {item.name for item in client.get_collections().collections}
        exists = collection in names
        points_count = client.get_collection(collection).points_count if exists else None
        return {"status": "ok", "collection": collection, "collection_exists": exists, "points_count": points_count}
    except Exception as exc:  # noqa: BLE001 - a health check must report, not raise
        logger.warning("[health] qdrant check failed: %s: %s", type(exc).__name__, exc)
        return {"status": "unavailable", "collection": collection}


def _model_status(module_name: str) -> str:
    """Read a model singleton without importing its module or loading it.

    If the module was never imported, the model cannot have been loaded.
    """
    module = sys.modules.get(module_name)
    if module is None:
        return "not_loaded"
    if getattr(module, "_model", None) is not None:
        return "loaded"
    return "failed" if getattr(module, "_load_failed", False) else "not_loaded"


def _llm_configured() -> bool:
    key = settings.LLM_API_KEY.strip()
    return bool(key) and key != llm_client.PLACEHOLDER_KEY


def _ping_llm() -> bool:
    """Make a 1-token completion; only used for ?deep=true."""
    try:
        llm_client.get_llm_client().chat.completions.create(
            model=settings.LLM_MODEL_NAME,
            messages=[{"role": "user", "content": "ping"}],
            max_tokens=1,
        )
        return True
    except Exception as exc:  # noqa: BLE001
        logger.warning("[health] llm ping failed: %s: %s", type(exc).__name__, exc)
        return False


def _check_llm(deep: bool) -> dict[str, Any]:
    configured = _llm_configured()
    result: dict[str, Any] = {"configured": configured, "model": settings.LLM_MODEL_NAME}
    if deep:
        result["reachable"] = configured and _ping_llm()
    return result


# Both "/api/health" and "/api/health/" answer directly (no 307 redirect).
@router.get("")
@router.get("/", include_in_schema=False)
def health_check(
    deep: bool = Query(False, description="Also make a 1-token LLM call (slower, costs a request)."),
) -> JSONResponse:
    """Report the status of FinDecode's components; 503 if Qdrant is unavailable."""
    qdrant = _check_qdrant()
    healthy = qdrant["status"] == "ok"
    body = {
        "status": "healthy" if healthy else "degraded",
        "components": {
            "api": "ok",
            "qdrant": qdrant,
            "embedding": _model_status("backend.ingestion.embedder"),
            "reranker": _model_status("backend.retrieval.reranker"),
            "llm": _check_llm(deep),
        },
    }
    return JSONResponse(status_code=200 if healthy else 503, content=body)

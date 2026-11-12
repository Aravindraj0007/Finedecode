"""Singleton cross-encoder reranker for the retrieval pipeline."""

from __future__ import annotations

import logging
import threading
from pathlib import Path

import torch
from sentence_transformers import CrossEncoder

from config import settings

logger = logging.getLogger(__name__)

_model: CrossEncoder | None = None
_device: str | None = None
# Tracks whether the last load attempt failed so we skip retries in-process.
_load_failed: bool = False
_model_lock = threading.Lock()


def get_reranker_model() -> CrossEncoder | None:
    """Load BAAI/bge-reranker-v2-m3 once, using CUDA when it is available.

    Returns None (and logs the error) if the model cannot be loaded, so that
    callers can fall back to the original Qdrant-ranked results instead of
    crashing the whole request.
    """
    # Double-checked locking, as in embedder.get_embedding_model().
    if _model is not None or _load_failed:
        # A failed load is not retried in this process.
        return _model
    with _model_lock:
        if _model is None and not _load_failed:
            _load_reranker_model()
    return _model


def _load_reranker_model() -> None:
    """Load the cross-encoder into the module globals. Call with _model_lock held."""
    global _model, _device, _load_failed

    cuda_available = torch.cuda.is_available()
    requested_device = settings.RERANKER_DEVICE.lower()
    _device = requested_device if requested_device != "cuda" or cuda_available else "cpu"
    if requested_device == "cuda" and not cuda_available:
        logger.warning("[reranker] CUDA unavailable; falling back to CPU.")

    logger.info(
        "[reranker] Loading %s on %s (cuda_available=%s)",
        settings.RERANKER_MODEL_NAME,
        _device,
        cuda_available,
    )
    try:
        _model = CrossEncoder(
            settings.RERANKER_MODEL_NAME,
            device=_device,
            cache_folder=settings.RERANKER_CACHE_DIR,
            local_files_only=Path(settings.RERANKER_MODEL_NAME).is_dir(),
        )
        logger.info("[reranker] Model ready on %s", _device)
    except Exception as exc:  # noqa: BLE001
        _load_failed = True
        logger.error(
            "[reranker] FAILED to load %s — reranking disabled for this process. "
            "Error: %s: %s",
            settings.RERANKER_MODEL_NAME,
            type(exc).__name__,
            exc,
        )
        _model = None


def rerank_results(query: str, results: list[dict], top_n: int) -> list[dict]:
    """Score retrieved chunks against *query* and return the strongest evidence.

    The original Qdrant score is retained as ``score`` and the cross-encoder
    score is stored in ``rerank_score`` for diagnostics and auditability.

    If the reranker model is unavailable or inference fails, logs the error
    and returns the top-``top_n`` results sorted by the original Qdrant score
    rather than raising an exception.
    """
    if not results:
        return []
    if not isinstance(top_n, int) or top_n < 1:
        raise ValueError(f"top_n must be a positive integer, got {top_n!r}")

    model = get_reranker_model()
    if model is None:
        # Reranker unavailable — fall back to original Qdrant ordering.
        logger.warning(
            "[reranker] Model unavailable; returning top-%d by Qdrant score (no reranking).",
            top_n,
        )
        return sorted(results, key=lambda r: r.get("score", 0.0), reverse=True)[:top_n]

    pairs = [(query, item.get("payload", {}).get("child_text", "")) for item in results]
    try:
        scores = model.predict(
            pairs,
            batch_size=settings.RERANKER_BATCH_SIZE,
            show_progress_bar=False,
        )
    except Exception as exc:  # noqa: BLE001
        logger.error(
            "[reranker] Inference error — falling back to Qdrant score ordering. "
            "Error: %s: %s",
            type(exc).__name__,
            exc,
        )
        return sorted(results, key=lambda r: r.get("score", 0.0), reverse=True)[:top_n]

    scored = []
    for item, score in zip(results, scores):
        enriched = dict(item)
        enriched["rerank_score"] = float(score)
        scored.append(enriched)

    scored.sort(key=lambda item: item["rerank_score"], reverse=True)
    selected = scored[:top_n]
    logger.info(
        "[reranker] device=%s candidates=%d batch_size=%d selected=%d scores=%s",
        _device or "cpu",
        len(results),
        settings.RERANKER_BATCH_SIZE,
        len(selected),
        [round(item["rerank_score"], 4) for item in selected],
    )
    return selected

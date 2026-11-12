# =============================================================================
# FinDecode - Embedding Generator
# =============================================================================
# This module generates dense vector embeddings for document chunks using
# the BAAI/bge-m3 embedding model via the sentence-transformers library.
#
# BAAI/bge-m3 Features:
#   - Multilingual support (100+ languages, including Hindi and English).
#   - 1024-dimensional dense vectors.
#   - Optimized for retrieval tasks.
#   - Supports long documents (up to 8192 tokens per input).
#
# Key Design Decisions:
#   - The model is loaded ONCE and cached (singleton pattern); a lock makes
#     sure two concurrent first requests do not both load it.
#   - CUDA is used when available (automatic detection).
#   - Batch embedding with configurable batch size.
#   - CUDA OOM recovery: catch OOM, clear cache, retry with half batch.
#   - Vector dimension is determined from actual model output, not hard-coded.
#   - Only CHILD chunks are embedded (parents are stored as text payload).
#
# Dependencies:
#   - sentence_transformers : SentenceTransformer model
#   - torch                 : PyTorch backend for GPU computation
#   - config                : EMBEDDING_MODEL_NAME, EMBEDDING_DEVICE,
#                             EMBEDDING_CACHE_DIR, EMBEDDING_BATCH_SIZE
# =============================================================================

import logging
import threading
from pathlib import Path

import numpy as np
import torch
from sentence_transformers import SentenceTransformer

from config import settings

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Module-level singleton for the embedding model.
# Loaded once on first call to get_embedding_model().
# ---------------------------------------------------------------------------
_model: SentenceTransformer | None = None
_vector_dimension: int | None = None
_model_lock = threading.Lock()


def log_device_info() -> dict:
    """
    Log and return CUDA/GPU diagnostic information.

    This is called once when the embedding model is first loaded to
    confirm that GPU acceleration is actually active (not just installed).

    Returns:
        A dict with keys:
            - cuda_available (bool)
            - device (str)
            - gpu_name (str or None)
            - cuda_version (str or None)
            - pytorch_version (str)
    """
    cuda_available = torch.cuda.is_available()
    device = "cuda" if cuda_available else "cpu"
    gpu_name = torch.cuda.get_device_name(0) if cuda_available else None
    cuda_version = torch.version.cuda if cuda_available else None

    info = {
        "cuda_available": cuda_available,
        "device": device,
        "gpu_name": gpu_name,
        "cuda_version": cuda_version,
        "pytorch_version": torch.__version__,
    }

    logger.info(
        "Embedding device: cuda_available=%s device=%s gpu=%s cuda=%s torch=%s",
        cuda_available, device, gpu_name or "N/A", cuda_version or "N/A", torch.__version__,
    )

    if not cuda_available:
        logger.warning(
            "CUDA is NOT available. Embeddings will run on CPU "
            "(significantly slower). Verify your PyTorch installation."
        )

    return info


def get_embedding_model() -> SentenceTransformer:
    """
    Load and return the BAAI/bge-m3 embedding model (singleton).

    On the first call:
      1. Logs CUDA/GPU diagnostic info.
      2. Loads the model from HuggingFace (or local cache).
      3. Moves the model to the configured device (cuda/cpu).
      4. Determines the actual vector dimension from a test embedding.
      5. Caches the model for all subsequent calls.

    Returns:
        A SentenceTransformer model instance on the configured device.
    """
    # Double-checked locking: the fast path needs no lock once loaded; the
    # second check stops a thread that waited on the lock loading it again.
    if _model is not None:
        return _model
    with _model_lock:
        if _model is None:
            _load_embedding_model()
    return _model


def _load_embedding_model() -> None:
    """Load the model into the module globals. Call with _model_lock held."""
    global _model, _vector_dimension

    # -------------------------------------------------------------------------
    # Step 1: Log device diagnostics
    # -------------------------------------------------------------------------
    device_info = log_device_info()

    # Determine the actual device to use
    device = settings.EMBEDDING_DEVICE
    if device == "cuda" and not device_info["cuda_available"]:
        logger.warning(
            "Config says EMBEDDING_DEVICE=cuda but CUDA is unavailable. "
            "Falling back to CPU."
        )
        device = "cpu"

    # -------------------------------------------------------------------------
    # Step 2: Load the model
    # -------------------------------------------------------------------------
    logger.info(
        "Loading embedding model '%s' on device '%s'...",
        settings.EMBEDDING_MODEL_NAME,
        device,
    )
    model = SentenceTransformer(
        settings.EMBEDDING_MODEL_NAME,
        device=device,
        cache_folder=settings.EMBEDDING_CACHE_DIR,
        # A configured local model directory must never trigger slow Hub
        # metadata retries. Repository IDs retain the usual download behavior.
        local_files_only=Path(settings.EMBEDDING_MODEL_NAME).is_dir(),
    )

    # -------------------------------------------------------------------------
    # Step 3: Determine vector dimension from actual model output
    # -------------------------------------------------------------------------
    test_embedding = model.encode(
        ["test"],
        convert_to_numpy=True,
        normalize_embeddings=True,
    )
    _vector_dimension = test_embedding.shape[1]

    logger.info(
        "Model loaded successfully. Vector dimension: %d",
        _vector_dimension,
    )
    # Published last, so other threads never see a half-initialised model.
    _model = model


def get_vector_dimension() -> int:
    """
    Return the vector dimension of the loaded embedding model.

    Loads the model if it hasn't been loaded yet.

    Returns:
        The number of dimensions in each embedding vector (e.g., 1024).
    """
    global _vector_dimension

    if _vector_dimension is None:
        get_embedding_model()  # This sets _vector_dimension

    return _vector_dimension


def embed_texts(
    texts: list[str],
    batch_size: int | None = None,
    show_progress: bool = True,
) -> np.ndarray:
    """
    Generate embeddings for a list of text strings using batch processing.

    Features:
      - Batch processing with configurable batch size.
      - Progress bar via tqdm (sentence-transformers built-in).
      - Normalized embeddings for cosine similarity.
      - CUDA OOM recovery: halves batch size and retries.

    Args:
        texts         : List of text strings to embed.
        batch_size    : Number of texts per batch (default from config).
        show_progress : Whether to show a progress bar.

    Returns:
        A numpy array of shape (len(texts), vector_dim) with normalized
        embedding vectors.
    """
    if not texts:
        return np.array([])

    model = get_embedding_model()
    batch_size = batch_size or settings.EMBEDDING_BATCH_SIZE

    logger.info(
        "Embedding %d texts with batch_size=%d",
        len(texts),
        batch_size,
    )

    try:
        # -----------------------------------------------------------------
        # Primary embedding attempt with configured batch size
        # -----------------------------------------------------------------
        embeddings = model.encode(
            texts,
            batch_size=batch_size,
            show_progress_bar=show_progress,
            convert_to_numpy=True,
            normalize_embeddings=True,
        )
        return embeddings

    except torch.cuda.OutOfMemoryError:
        # -----------------------------------------------------------------
        # CUDA OOM Recovery: clear cache and retry with half batch size
        # -----------------------------------------------------------------
        logger.warning(
            "CUDA Out Of Memory with batch_size=%d. "
            "Clearing cache and retrying with batch_size=%d...",
            batch_size,
            batch_size // 2,
        )
        torch.cuda.empty_cache()

        reduced_batch = max(1, batch_size // 2)
        embeddings = model.encode(
            texts,
            batch_size=reduced_batch,
            show_progress_bar=show_progress,
            convert_to_numpy=True,
            normalize_embeddings=True,
        )
        logger.info("OOM recovery successful with batch_size=%d.", reduced_batch)
        return embeddings


def embed_query(query: str) -> np.ndarray:
    """
    Generate an embedding for a single query string.

    Used during retrieval to convert the user's question into a vector
    for similarity search against stored child chunks.

    Args:
        query: The user's query text.

    Returns:
        A 1D numpy array of shape (vector_dim,) with the normalized
        query embedding.
    """
    model = get_embedding_model()

    embedding = model.encode(
        [query],
        convert_to_numpy=True,
        normalize_embeddings=True,
    )

    return embedding[0]

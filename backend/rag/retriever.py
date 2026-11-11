# =============================================================================
# FinDecode - Retriever (Public Entry Point)
# =============================================================================
# This is the main retrieval entry point for the FinDecode RAG pipeline.
# It exposes a clean `retrieve()` function that FastAPI routes, agents,
# and test scripts can call directly.
#
# Usage:
#   from backend.rag.retriever import retrieve
#
#   results = retrieve(
#       query="What are the eligibility criteria for SBI home loans?",
#       top_k=5,
#       institution="SBI",
#   )
#
# The function delegates to parent_child_retriever.retrieve_with_parent_context
# which handles embedding, Qdrant search, parent restoration, and deduplication.
#
# Architecture:
#   FastAPI Route / Test Script
#       ↓
#   retrieve()  ← THIS FILE
#       ↓
#   retrieve_with_parent_context()  ← parent_child_retriever.py
#       ↓
#   embed_query()                   ← embedder.py (BAAI/bge-m3 singleton)
#       ↓
#   search_vectors()                ← qdrant_manager.py
#       ↓
#   build_filter()                  ← metadata_filter.py
#
# Dependencies:
#   - backend.rag.parent_child_retriever : Core retrieval logic
#   - backend.rag.context_builder        : Context assembly for LLM
# =============================================================================

import logging
from typing import Optional

from config import settings

from backend.rag.parent_child_retriever import (
    RETRIEVAL_SCORE_THRESHOLD,
    retrieve_with_parent_context,
)

logger = logging.getLogger(__name__)


def retrieve(
    query: str,
    top_k: Optional[int] = None,
    top_n: Optional[int] = None,
    institution: Optional[str] = None,
    institutions: Optional[list[str]] = None,
    source_type: Optional[str] = None,
    category: Optional[str] = None,
    document_name: Optional[str] = None,
    score_threshold: float = RETRIEVAL_SCORE_THRESHOLD,
    collection_name: Optional[str] = None,
    fallback_without_institution: bool = False,
) -> dict:
    """
    Retrieve the top-K most relevant child chunks and their parent context.

    This is the single public entry point for the FinDecode retrieval engine.
    It is safe to call from FastAPI routes, CLI scripts, and test suites.

    Args:
        query           : The user's question in natural language.
        top_k           : Number of child chunks to retrieve (default: 5).
        institution     : Optional single institution code (e.g., "SBI").
                          Restricts retrieval to that institution only.
        institutions    : Optional list of institution codes for multi-institution
                          OR filtering (e.g., ["SBI", "HDFC"]). Combined with
                          the other filters using AND.
        source_type     : Optional source_type filter ("bank" or "regulator").
        category        : Optional category filter (e.g., "Home Loan").
        document_name   : Optional specific document filename filter.
        score_threshold : Minimum cosine similarity score (default: 0.0).
        collection_name : Override the Qdrant collection name.
        fallback_without_institution : Retry once without the institution
                          filter if the filtered search finds nothing.

    Returns:
        A structured dict with keys:
            "query"          : The original query string.
            "top_k"          : Requested number of results.
            "score_threshold": Minimum score applied.
            "results"        : List of matching child chunks with parent context.
            "unique_parents" : Deduplicated list of unique parent contexts.
            "message"        : Present only when no results are found.

    Raises:
        ValueError: If query is empty or whitespace.
        ValueError: If top_k is not a positive integer.

    Examples:
        # Institution-specific retrieval
        results = retrieve(
            query="What is the minimum balance for SBI savings account?",
            institution="SBI",
        )

        # General retrieval (searches all institutions)
        results = retrieve(
            query="What documents are required for opening a savings account?",
        )

        # Multi-institution comparison
        results = retrieve(
            query="Compare savings account requirements.",
            institutions=["SBI", "HDFC"],
        )
    """
    logger.info(
        "[retrieve] query=%r | top_k=%d | institution=%s",
        query[:80],
        top_k or settings.RETRIEVAL_INITIAL_TOP_K,
        institution or institutions or "ALL",
    )

    return retrieve_with_parent_context(
        query=query,
        top_k=top_k,
        top_n=top_n,
        institution=institution,
        institutions=institutions,
        source_type=source_type,
        category=category,
        document_name=document_name,
        score_threshold=score_threshold,
        collection_name=collection_name,
        fallback_without_institution=fallback_without_institution,
    )

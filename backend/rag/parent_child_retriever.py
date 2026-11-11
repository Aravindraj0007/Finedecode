# =============================================================================
# FinDecode - Parent-Child Retriever
# =============================================================================
# This module implements the core parent-child retrieval strategy AND the
# parent context restoration layer.
#
# Two distinct responsibilities live here:
#
#  A. retrieve_with_parent_context()
#     ─────────────────────────────
#     The primary end-to-end retrieval function.
#     Embeds the query → searches Qdrant → reads parent_text from payload →
#     deduplicates → returns structured dict.
#     (Used by retriever.py as the single public entry point.)
#
#  B. restore_parent_context()
#     ─────────────────────────
#     A self-contained "restoration" function that accepts already-retrieved
#     child results (the output of retrieve()) and performs:
#       1. Per-result validation (8 required fields)
#       2. Normalized child→parent relationship validation
#       3. Parent deduplication by parent_id
#       4. Richer unique-parent metadata (best_child_score, category, page)
#       5. Invalid-result counting and logging
#     This is the function consumed by context_builder.build_context().
#
# Parent-Child Contract:
#   - Every Qdrant point stores: child_id, parent_id, child_text, parent_text.
#   - child_text was derived exclusively from its corresponding parent_text.
#   - This relationship is guaranteed by the ingestion pipeline.
#
# Key Design Decisions:
#   - parent_text is read directly from the stored payload (never re-embedded).
#   - Duplicate parents are handled — only unique parent contexts are returned.
#   - Cross-institution safety: identity key is (institution + parent_id).
#   - Validation confirms all 8 required fields are present.
#   - Invalid results are logged and excluded, NOT silently dropped.
#
# Dependencies:
#   - backend.ingestion.embedder  : embed_query (BAAI/bge-m3 singleton)
#   - backend.rag.qdrant_manager  : search_vectors
#   - backend.rag.metadata_filter : build_filter
# =============================================================================

import logging
import unicodedata
from typing import Optional

from backend.ingestion.embedder import embed_query
from backend.rag.metadata_filter import build_filter
from backend.rag.qdrant_manager import search_vectors
from backend.rag.reranker import rerank_results
from config import settings

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Configurable minimum relevance score.
# Results below this threshold are filtered out before restoration.
# Set to 0.0 to return all results regardless of score.
# ---------------------------------------------------------------------------
RETRIEVAL_SCORE_THRESHOLD: float = 0.0

# ---------------------------------------------------------------------------
# Required fields for every child retrieval result.
# All 8 of these must be present and non-empty for a result to be valid.
# ---------------------------------------------------------------------------
_REQUIRED_FIELDS = (
    "parent_id",
    "child_id",
    "parent_text",
    "child_text",
    "institution",
    "document_name",
    "page",
    "score",
)


# =============================================================================
# TEXT NORMALIZATION (deterministic — no LLM, no embeddings)
# =============================================================================

def _normalize_text(text: str) -> str:
    """
    Normalize text for deterministic child→parent relationship validation.

    Normalization steps:
      1. Unicode NFC normalization (handles composed/decomposed codepoints).
      2. Lowercase.
      3. Collapse all whitespace runs (spaces, tabs, newlines) to a single space.
      4. Strip leading/trailing whitespace.

    This handles minor whitespace differences introduced by PDF extraction
    and chunking without resorting to fuzzy matching or LLM calls.

    Args:
        text: Raw text string.

    Returns:
        Normalized text string.
    """
    # Step 1: Unicode normalize
    text = unicodedata.normalize("NFC", text)
    # Step 2: Lowercase
    text = text.lower()
    # Step 3: Collapse whitespace
    text = " ".join(text.split())
    return text.strip()


def _validate_parent_child_relationship(result: dict) -> bool:
    """
    Deterministically verify that child_text belongs to parent_text.

    Uses normalized text comparison. Because child chunks are generated
    exclusively from their parent text during ingestion, the normalized
    child content must be found within the normalized parent content.

    This is a structural validation — no LLM, no embeddings.

    Args:
        result: A retrieval result dict containing child_text and parent_text.

    Returns:
        True if the child belongs to the parent, False otherwise.
    """
    child_norm  = _normalize_text(result.get("child_text",  ""))
    parent_norm = _normalize_text(result.get("parent_text", ""))
    if not child_norm or not parent_norm:
        return False
    return child_norm in parent_norm


def _validate_result_fields(result: dict) -> list[str]:
    """
    Validate that a retrieval result has all 8 required fields.

    Returns a list of human-readable failure messages.
    An empty list means the result is valid.

    Args:
        result: A retrieval result dict.

    Returns:
        List of validation failure messages (empty if valid).
    """
    failures = []
    for field in _REQUIRED_FIELDS:
        val = result.get(field)
        # Page can be 0 (valid), score can be 0.0 (valid) — check for None
        if val is None:
            failures.append(f"field '{field}' is missing (None)")
            continue
        # For string fields, also check for empty string
        if isinstance(val, str) and not val.strip():
            failures.append(f"field '{field}' is empty string")
    return failures


# =============================================================================
# RESTORE PARENT CONTEXT  (Phase 3 primary function)
# =============================================================================

def restore_parent_context(retrieval_output: dict) -> dict:
    """
    Validate, restore, and deduplicate parent contexts from retrieval results.

    This is the Phase 3 entry point. It accepts the output of retrieve() and
    produces a fully validated, structured result ready for context_builder.

    Processing steps:
      1. Accept child results from retrieve() / retrieve_with_parent_context().
      2. Validate all 8 required fields for each result.
      3. Validate the child→parent relationship (deterministic normalization).
      4. Deduplicate parent contexts by parent_id (preserving child ranking).
      5. Build unique_parents list ordered by first/highest-ranked child score.
      6. Count valid and invalid results.
      7. Return enriched structured output.

    Args:
        retrieval_output: The dict returned by retrieve(). Must contain:
                          "query"   (str)
                          "results" (list of child result dicts)

    Returns:
        A structured dict:
        {
            "query": str,
            "child_results": [
                {
                    "rank": int,
                    "score": float,
                    "institution": str,
                    "source_type": str,
                    "source": str,
                    "document_name": str,
                    "document_type": str,
                    "category": str,
                    "page": int,
                    "parent_id": str,
                    "child_id": str,
                    "parent_text": str,
                    "child_text": str,
                    "parent_child_valid": bool,
                }
            ],
            "unique_parents": [
                {
                    "parent_id": str,
                    "institution": str,
                    "document_name": str,
                    "category": str,
                    "page": int,
                    "parent_text": str,
                    "best_child_score": float,
                }
            ],
            "valid_results": int,
            "invalid_results": int,
            "parent_child_valid_count": int,
            "parent_child_invalid_count": int,
        }
    """
    query   = retrieval_output.get("query", "")
    raw     = retrieval_output.get("results", [])

    logger.info("[restore_parent_context] Input: %d raw results for query=%r",
                len(raw), query[:80])

    child_results   = []
    unique_parents  = {}   # parent_id → parent dict (deduplication)
    valid_count     = 0
    invalid_count   = 0
    pc_valid        = 0
    pc_invalid      = 0

    for rank, result in enumerate(raw, 1):
        # ------------------------------------------------------------------
        # Step 1: Validate all 8 required fields
        # ------------------------------------------------------------------
        field_failures = _validate_result_fields(result)
        if field_failures:
            invalid_count += 1
            logger.warning(
                "[restore_parent_context] Rank %d INVALID — skipping. "
                "Failures: %s", rank, field_failures
            )
            continue

        # ------------------------------------------------------------------
        # Step 2: Extract fields
        # ------------------------------------------------------------------
        score        = result["score"]
        institution  = result["institution"]
        parent_id    = result["parent_id"]
        child_id     = result["child_id"]
        parent_text  = result["parent_text"]
        child_text   = result["child_text"]

        # ------------------------------------------------------------------
        # Step 3: Validate child→parent relationship (deterministic)
        # ------------------------------------------------------------------
        pc_valid_flag = _validate_parent_child_relationship(result)
        if pc_valid_flag:
            pc_valid += 1
        else:
            pc_invalid += 1
            logger.warning(
                "[restore_parent_context] child_id=%s may not belong to "
                "parent_id=%s (normalization check failed). "
                "Including result but flagging.", child_id, parent_id
            )

        # ------------------------------------------------------------------
        # Step 4: Build child result with rank
        # ------------------------------------------------------------------
        child_entry = {
            "rank":              rank,
            "score":             score,
            "rerank_score":      result.get("rerank_score"),
            "institution":       institution,
            "source_type":       result.get("source_type", ""),
            "source":            result.get("source", ""),
            "document_name":     result.get("document_name", ""),
            "document_type":     result.get("document_type", ""),
            "category":          result.get("category", ""),
            "page":              result.get("page", 0),
            "parent_id":         parent_id,
            "child_id":          child_id,
            "parent_text":       parent_text,
            "child_text":        child_text,
            "effective_date":    result.get("effective_date"),
            "parent_child_valid": pc_valid_flag,
        }
        child_results.append(child_entry)
        valid_count += 1

        # ------------------------------------------------------------------
        # Step 5: Deduplicate parents by parent_id
        # Cross-institution safety: key is (institution, parent_id)
        # However, the ingestion pipeline guarantees globally unique parent_ids
        # (since they embed the institution code in the ID), so parent_id alone
        # is the canonical key. We still record institution for traceability.
        # ------------------------------------------------------------------
        if parent_id not in unique_parents:
            unique_parents[parent_id] = {
                "parent_id":       parent_id,
                "institution":     institution,
                "document_name":   result.get("document_name", ""),
                "category":        result.get("category", ""),
                "page":            result.get("page", 0),
                "parent_text":     parent_text,
                "best_child_score": score,   # first child is highest-scored
            }
        # If already seen, update best_child_score if this child scores higher
        # (results arrive in descending score order, so this rarely fires)
        elif score > unique_parents[parent_id]["best_child_score"]:
            unique_parents[parent_id]["best_child_score"] = score

    # Unique parents list ordered by insertion order (= highest-child-score first)
    unique_parents_list = list(unique_parents.values())

    logger.info(
        "[restore_parent_context] Complete: valid=%d, invalid=%d, "
        "unique_parents=%d, pc_valid=%d, pc_invalid=%d",
        valid_count, invalid_count, len(unique_parents_list), pc_valid, pc_invalid,
    )

    return {
        "query":                     query,
        "child_results":             child_results,
        "unique_parents":            unique_parents_list,
        "valid_results":             valid_count,
        "invalid_results":           invalid_count,
        "parent_child_valid_count":  pc_valid,
        "parent_child_invalid_count": pc_invalid,
    }


# =============================================================================
# END-TO-END RETRIEVAL (primary function used by retriever.py)
# =============================================================================

def retrieve_with_parent_context(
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
    End-to-end retrieval: embed query → search Qdrant → restore parent context.

    Used by retriever.py as the primary retrieval engine.

    Args:
        query           : The user's question in natural language.
        top_k           : Number of child chunks to retrieve.
        institution     : Optional single institution filter (e.g., "SBI").
        institutions    : Optional list of institutions for OR filtering.
        source_type     : Optional source_type filter ("bank" or "regulator").
        category        : Optional category filter (e.g., "Home Loan").
        document_name   : Optional specific document filename filter.
        score_threshold : Minimum cosine similarity score to include a result.
        collection_name : Qdrant collection to search (default: bank_knowledge).
        fallback_without_institution : If True and the institution-filtered
                          search returns nothing, search once more without
                          the institution condition (other conditions kept).

    Returns:
        A dict containing:
            "query"                      : str
            "top_k"                      : int
            "score_threshold"            : float
            "results"                    : list of flat child result dicts
                                           (compatible with the existing API)
            "unique_parents"             : list of unique parent context dicts
            "valid_results"              : int
            "invalid_results"            : int
            "parent_child_valid_count"   : int
            "parent_child_invalid_count" : int
            "institution_filter_fallback": bool (True if the retry ran)
            "message"                    : str  (only when no results)

    Raises:
        ValueError: If query is empty or whitespace only.
        ValueError: If top_k is not a positive integer.
    """
    # ------------------------------------------------------------------
    # Input Validation
    # ------------------------------------------------------------------
    top_k = settings.RETRIEVAL_INITIAL_TOP_K if top_k is None else top_k
    top_n = settings.RETRIEVAL_TOP_N if top_n is None else top_n
    if not isinstance(top_k, int) or top_k < 1:
        raise ValueError(f"top_k must be a positive integer, got: {top_k!r}")
    if not isinstance(top_n, int) or top_n < 1:
        raise ValueError(f"top_n must be a positive integer, got: {top_n!r}")

    query = query.strip() if query else ""
    if not query:
        raise ValueError(
            "Query must be a non-empty string. "
            "Empty or whitespace-only queries are not allowed."
        )

    collection = collection_name or settings.QDRANT_BANK_COLLECTION
    logger.info(
        "[retrieve_with_parent_context] query=%r | initial_top_k=%d | top_n=%d | institution=%s",
        query[:80], top_k, top_n, institution or institutions or "ALL",
    )

    # ------------------------------------------------------------------
    # Build Qdrant Metadata Filter (all conditions AND-ed together)
    # ------------------------------------------------------------------
    other_conditions = {
        "source_type": source_type,
        "category": category,
        "document_name": document_name,
    }
    has_institution_filter = bool(institution or institutions)
    query_filter = build_filter(
        institution=institution,
        institutions=institutions,
        **other_conditions,
    )

    # ------------------------------------------------------------------
    # Embed the Query (BAAI/bge-m3 singleton, CUDA if available)
    # ------------------------------------------------------------------
    logger.info("[retrieve_with_parent_context] Generating query embedding...")
    query_vector = embed_query(query)
    logger.info("[retrieve_with_parent_context] Query vector dim=%d", len(query_vector))

    # ------------------------------------------------------------------
    # Search Qdrant for Top-K Child Chunks
    # ------------------------------------------------------------------
    logger.info("[retrieve_with_parent_context] Searching collection '%s'...", collection)
    raw_results = search_vectors(
        collection_name=collection,
        query_vector=query_vector,
        top_k=top_k,
        query_filter=query_filter,
    )
    logger.info("[retrieve_with_parent_context] Qdrant returned %d raw results", len(raw_results))

    # An institution filter can match nothing (e.g. that bank is not ingested
    # yet). Rather than answer from no evidence, retry once without it.
    used_fallback = False
    if not raw_results and has_institution_filter and fallback_without_institution:
        logger.warning(
            "[retrieve_with_parent_context] institution filter %s matched nothing; "
            "retrying without institution filter",
            institutions or institution,
        )
        used_fallback = True
        raw_results = search_vectors(
            collection_name=collection,
            query_vector=query_vector,
            top_k=top_k,
            query_filter=build_filter(**other_conditions),
        )
        logger.info("[retrieve_with_parent_context] Fallback returned %d raw results", len(raw_results))

    # ------------------------------------------------------------------
    # Apply Score Threshold
    # ------------------------------------------------------------------
    if score_threshold > 0.0:
        raw_results = [r for r in raw_results if r["score"] >= score_threshold]
        logger.info(
            "[retrieve_with_parent_context] %d results after score_threshold=%.3f",
            len(raw_results), score_threshold,
        )

    # Cross-encoder reranking compares the query against every Qdrant
    # candidate before only the top evidence is restored into prompt context.
    if raw_results:
        logger.info("[retrieve_with_parent_context] Reranking %d candidates...", len(raw_results))
        raw_results = rerank_results(query, raw_results, top_n=top_n)

    # ------------------------------------------------------------------
    # Handle No Results
    # ------------------------------------------------------------------
    if not raw_results:
        logger.info("[retrieve_with_parent_context] No results for query=%r", query)
        return {
            "query":                     query,
            "top_k":                     top_k,
            "top_n":                     top_n,
            "score_threshold":           score_threshold,
            "results":                   [],
            "unique_parents":            [],
            "valid_results":             0,
            "invalid_results":           0,
            "parent_child_valid_count":  0,
            "parent_child_invalid_count": 0,
            "institution_filter_fallback": used_fallback,
            "message":                   "No relevant knowledge was found.",
        }

    # ------------------------------------------------------------------
    # Build flat results list (from Qdrant payloads)
    # ------------------------------------------------------------------
    flat_results = []
    for raw in raw_results:
        payload = raw["payload"]
        score   = raw["score"]
        flat_results.append({
            "score":         score,
            "rerank_score":  raw.get("rerank_score"),
            "institution":   payload.get("institution", ""),
            "source_type":   payload.get("source_type", ""),
            "source":        payload.get("source", ""),
            "document_name": payload.get("document_name", ""),
            "document_type": payload.get("document_type", ""),
            "category":      payload.get("category", ""),
            "page":          payload.get("page", 0),
            "parent_id":     payload.get("parent_id", ""),
            "child_id":      payload.get("child_id", ""),
            "parent_text":   payload.get("parent_text", ""),
            "child_text":    payload.get("child_text", ""),
            "effective_date": payload.get("effective_date"),
        })

    # ------------------------------------------------------------------
    # Run restore_parent_context for validation + deduplication
    # ------------------------------------------------------------------
    restored = restore_parent_context({
        "query":   query,
        "results": flat_results,
    })

    # ------------------------------------------------------------------
    # Return merged output (flat "results" key for backward compat +
    # full restored metadata)
    # ------------------------------------------------------------------
    return {
        "query":                     query,
        "top_k":                     top_k,
        "top_n":                     top_n,
        "score_threshold":           score_threshold,
        # "results" = flat child dicts (backward-compatible with retriever.py API)
        "results":                   flat_results,
        # "unique_parents" = deduplicated parent contexts (enriched)
        "unique_parents":            restored["unique_parents"],
        "valid_results":             restored["valid_results"],
        "invalid_results":           restored["invalid_results"],
        "parent_child_valid_count":  restored["parent_child_valid_count"],
        "parent_child_invalid_count": restored["parent_child_invalid_count"],
        "institution_filter_fallback": used_fallback,
    }

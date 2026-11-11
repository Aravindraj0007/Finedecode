# =============================================================================
# FinDecode - Context Builder
# =============================================================================
# This module converts validated parent-child retrieval results into a clean,
# structured evidence context ready to be passed to the Llama Response Agent.
#
# Two output forms are provided:
#
#   A. build_context(query, restored_results)
#      ────────────────────────────────────────
#      The primary Phase 3 entry point.
#      Accepts the output of restore_parent_context() and returns BOTH a
#      structured Python dict (for the Response Agent) AND a formatted string
#      (for prompting Llama). The structured dict is the primary output.
#
#   B. build_context_from_retrieve(retrieval_results)
#      ─────────────────────────────────────────────────
#      Convenience wrapper that accepts the output of retrieve() directly
#      (backward-compatible with Phase 2 code).
#
#   C. build_compact_context(retrieval_results)
#      ──────────────────────────────────────────
#      Compact child-only view for debugging / UI display.
#
#   D. format_unique_parents(retrieval_results)
#      ──────────────────────────────────────────
#      Formats unique parent contexts as a readable string.
#
# Context Assembly Rules:
#   - Results are ordered by Qdrant similarity score (descending).
#   - Every source block preserves full source traceability.
#   - No text is fabricated — everything comes from the Qdrant payload.
#   - This module does NOT call Llama or any other LLM.
#   - This module does NOT perform vector search.
#   - Context size is controllable via max_chars.
#
# Dependencies:
#   - None (pure Python utility)
# =============================================================================

import logging
from typing import Optional

from backend.ingestion.pdf_loader import clean_rupee_symbol

logger = logging.getLogger(__name__)

# Default maximum context character limit (~3,000 tokens @ 4 chars/token)
DEFAULT_MAX_CHARS = 12_000




# =============================================================================
# PRIMARY CONTEXT BUILDER  (Phase 3 entry point)
# =============================================================================

def build_context(
    query: str,
    restored_results: dict,
    max_chars: int = DEFAULT_MAX_CHARS,
) -> dict:
    """
    Build structured evidence context from validated parent-child results.

    This is the Phase 3 context builder. It accepts the output of
    restore_parent_context() and returns a structured dict for the Response
    Agent plus a formatted string suitable for the Llama prompt.

    Args:
        query            : The original user query string.
        restored_results : The dict returned by restore_parent_context().
                           Must contain "child_results" and "unique_parents".
        max_chars        : Maximum characters for the formatted string context.
                           Does not affect the structured dict output.

    Returns:
        A dict:
        {
            "query": str,
            "sources": [
                {
                    "rank": int,
                    "score": float,
                    "rerank_score": float | None,
                    "institution": str,
                    "source_type": str,
                    "source": str,
                    "document_name": str,
                    "document_type": str,
                    "category": str,
                    "page": int,       # 0-based, as stored at ingestion
                    "parent_id": str,
                    "child_id": str,
                    "parent_text": str,
                    "child_text": str,
                    "parent_child_valid": bool,
                }
            ],
            "unique_parent_contexts": [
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
            "formatted_context": str,   # one block per unique parent, 1-based pages
        }
    """
    child_results   = restored_results.get("child_results", [])
    unique_parents  = restored_results.get("unique_parents", [])
    valid_count     = restored_results.get("valid_results", 0)
    invalid_count   = restored_results.get("invalid_results", 0)
    pc_valid        = restored_results.get("parent_child_valid_count", 0)
    pc_invalid      = restored_results.get("parent_child_invalid_count", 0)

    if not child_results:
        logger.info("[build_context] No child results — returning empty context.")
        return {
            "query":                     query,
            "sources":                   [],
            "unique_parent_contexts":    [],
            "valid_results":             valid_count,
            "invalid_results":           invalid_count,
            "parent_child_valid_count":  pc_valid,
            "parent_child_invalid_count": pc_invalid,
            "formatted_context":         "",
        }

    # ------------------------------------------------------------------
    # Build structured sources list (preserves all metadata)
    # ------------------------------------------------------------------
    sources = []
    for result in child_results:
        sources.append({
            "rank":              result.get("rank", 0),
            "score":             result.get("score", 0.0),
            "rerank_score":      result.get("rerank_score"),  # None if not reranked
            "institution":       result.get("institution", ""),
            "source_type":       result.get("source_type", ""),
            "source":            result.get("source", ""),
            "document_name":     result.get("document_name", ""),
            "document_type":     result.get("document_type", ""),
            "category":          result.get("category", ""),
            "page":              result.get("page", 0),
            "effective_date":    result.get("effective_date"),  # None if unknown
            "parent_id":         result.get("parent_id", ""),
            "child_id":          result.get("child_id", ""),
            "parent_text":       clean_rupee_symbol(result.get("parent_text", "")),
            "child_text":        clean_rupee_symbol(result.get("child_text", "")),
            "parent_child_valid": result.get("parent_child_valid", False),
        })

    # ------------------------------------------------------------------
    # Build structured unique_parent_contexts list
    # ------------------------------------------------------------------
    unique_parent_contexts = []
    for parent in unique_parents:
        unique_parent_contexts.append({
            "parent_id":       parent.get("parent_id", ""),
            "institution":     parent.get("institution", ""),
            "document_name":   parent.get("document_name", ""),
            "category":        parent.get("category", ""),
            "page":            parent.get("page", 0),
            "parent_text":     clean_rupee_symbol(parent.get("parent_text", "")),
            "best_child_score": parent.get("best_child_score", 0.0),
        })

    # ------------------------------------------------------------------
    # Build formatted string context for Llama prompt injection
    # ------------------------------------------------------------------
    # The question is not included here; the prompt builder adds it separately.
    formatted = _build_formatted_string(sources, max_chars)

    logger.info(
        "[build_context] Built context: %d sources, %d unique parents, ~%d chars",
        len(sources), len(unique_parent_contexts), len(formatted),
    )

    return {
        "query":                     query,
        "sources":                   sources,
        "unique_parent_contexts":    unique_parent_contexts,
        "valid_results":             valid_count,
        "invalid_results":           invalid_count,
        "parent_child_valid_count":  pc_valid,
        "parent_child_invalid_count": pc_invalid,
        "formatted_context":         formatted,
    }


def display_page(page: int | str | None) -> int | str | None:
    """Convert a stored 0-based page index into the 1-based page a reader sees.

    Ingestion stores pages 0-based; prompts and API citations use the human
    (PDF viewer) page number, i.e. page + 1.
    """
    try:
        return int(page) + 1
    except (TypeError, ValueError):
        return page


def _build_formatted_string(
    sources: list[dict],
    max_chars: int,
) -> str:
    """
    Build the evidence text the LLM reads (one block per unique parent).

    Several retrieved children often share one parent chunk; repeating that
    parent text wastes context, so each parent is shown once, in the order of
    its best-ranked child. Only the metadata the model needs to cite is kept.

    Args:
        sources  : List of source dicts from build_context().
        max_chars: Maximum character count for the output.

    Returns:
        A multi-line string with numbered SOURCE blocks.
    """
    unique_sources: list[dict] = []
    seen: set = set()
    for source in sorted(sources, key=lambda s: s.get("rank", 0)):
        key = source.get("parent_id") or (
            source.get("institution"), source.get("document_name"),
            source.get("page"), source.get("parent_text"),
        )
        if key not in seen:
            seen.add(key)
            unique_sources.append(source)

    blocks: list[str] = []
    total_chars = 0
    for number, source in enumerate(unique_sources, 1):
        lines = [
            f"SOURCE {number}",
            f"Institution: {source.get('institution', 'N/A')}",
            f"Document: {source.get('document_name', 'N/A')}",
            f"Page: {display_page(source.get('page', 0))}",
        ]
        # Lets the model prefer the newer of two conflicting documents.
        if source.get("effective_date"):
            lines.append(f"Effective date: {source['effective_date']}")
        block = "\n".join(lines + ["Text:", source.get("parent_text", "").strip()])
        if total_chars + len(block) > max_chars:
            omitted = len(unique_sources) - len(blocks)
            blocks.append(f"[Context truncated: {omitted} additional source(s) omitted]")
            logger.info(
                "[build_context] Formatted string truncated at source %d/%d",
                len(blocks) - 1, len(unique_sources),
            )
            break
        blocks.append(block)
        total_chars += len(block)

    return "\n\n".join(blocks)


# =============================================================================
# CONVENIENCE WRAPPER (backward-compatible with retrieve() output)
# =============================================================================

def build_context_from_retrieve(
    retrieval_results: dict,
    max_chars: int = DEFAULT_MAX_CHARS,
) -> dict:
    """
    Build context directly from retrieve() output (convenience wrapper).

    Calls restore_parent_context() internally, then build_context().
    Use this when you have the raw retrieve() output and want to go straight
    to the final context in one call.

    Args:
        retrieval_results : The dict returned by retrieve().
        max_chars         : Maximum characters for the formatted string.

    Returns:
        The same structured dict as build_context().
    """
    from backend.rag.parent_child_retriever import restore_parent_context

    query    = retrieval_results.get("query", "")
    restored = restore_parent_context(retrieval_results)
    return build_context(query=query, restored_results=restored, max_chars=max_chars)


# =============================================================================
# LEGACY STRING-ONLY INTERFACE (kept for backward compatibility with Phase 2)
# =============================================================================

def build_context_string(
    retrieval_results: dict,
    max_chars: int = DEFAULT_MAX_CHARS,
) -> str:
    """
    Build a formatted context string from retrieve() output.

    Backward-compatible legacy interface that returns a plain string.
    New code should use build_context() or build_context_from_retrieve()
    which return structured dicts with richer metadata.

    Args:
        retrieval_results : The dict returned by retrieve().
        max_chars         : Maximum character count.

    Returns:
        A formatted multi-line string suitable for LLM prompt injection.
    """
    ctx = build_context_from_retrieve(retrieval_results, max_chars=max_chars)
    return ctx.get("formatted_context", "")


# =============================================================================
# COMPACT CONTEXT (debugging / UI display)
# =============================================================================

def build_compact_context(
    retrieval_results: dict,
    max_chars: int = DEFAULT_MAX_CHARS,
) -> str:
    """
    Build a compact context showing only child_text snippets.

    Useful for debugging or lightweight UI display — not for LLM prompting.

    Args:
        retrieval_results : The dict returned by retrieve().
        max_chars         : Maximum character count.

    Returns:
        A compact formatted context string.
    """
    results = retrieval_results.get("results", [])
    if not results:
        return "No relevant results found."

    lines = [f"COMPACT CONTEXT ({len(results)} results):", "=" * 50]
    total_chars = sum(len(l) for l in lines)

    for i, r in enumerate(results, 1):
        block = (
            f"\n[{i}] {r.get('institution', 'N/A')} | "
            f"{r.get('document_name', 'N/A')} | "
            f"Score: {r.get('score', 0):.3f}\n"
            f"{r.get('child_text', '').strip()[:300]}"
        )
        if total_chars + len(block) > max_chars:
            break
        lines.append(block)
        total_chars += len(block)

    return "\n".join(lines)


# =============================================================================
# FORMAT UNIQUE PARENTS (display / debugging)
# =============================================================================

def format_unique_parents(retrieval_results: dict) -> str:
    """
    Format unique parent contexts as a readable string.

    Works with both retrieve() output and build_context() output.

    Args:
        retrieval_results : Dict containing "unique_parents" or
                            "unique_parent_contexts" key.

    Returns:
        A formatted string listing each unique parent context.
    """
    # Accept both key names for flexibility
    unique_parents = (
        retrieval_results.get("unique_parent_contexts")
        or retrieval_results.get("unique_parents")
        or []
    )

    if not unique_parents:
        return "No unique parent contexts available."

    lines = [f"UNIQUE PARENT CONTEXTS ({len(unique_parents)} unique parents):"]
    for i, parent in enumerate(unique_parents, 1):
        lines.append(f"\n[Parent {i}]")
        lines.append(f"  Parent ID      : {parent.get('parent_id', 'N/A')}")
        lines.append(f"  Institution    : {parent.get('institution', 'N/A')}")
        lines.append(f"  Document       : {parent.get('document_name', 'N/A')}")
        lines.append(f"  Category       : {parent.get('category', 'N/A')}")
        lines.append(f"  Page           : {parent.get('page', 'N/A')}")
        best = parent.get("best_child_score")
        if best is not None:
            lines.append(f"  Best score     : {best:.4f}")
        lines.append(f"  Context (500c) : {parent.get('parent_text', '').strip()[:500]}")

    return "\n".join(lines)

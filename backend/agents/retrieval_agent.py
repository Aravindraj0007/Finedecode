# =============================================================================
# FinDecode - Retrieval Agent
# =============================================================================
# Finds the most relevant document chunks in Qdrant for the user's query and
# turns them into an evidence context for the Response Agent.
#
# Steps:
#   1. Institution filtering
#      - detect_institutions() finds banks / RBI named in the query, and the
#        search is restricted to those institutions plus RBI (RBI rules apply
#        to every bank). No institution named -> no institution filter.
#      - Not applied to uploaded-document queries (document_name given).
#      - If the filtered search finds nothing, it is retried once without
#        the institution filter.
#   2. Query embedding (BAAI/bge-m3), parent-child vector search, and
#      cross-encoder reranking - all inside retrieve_with_parent_context().
#   3. Context construction with source metadata for citations.
#
# Invocation:
#   Called by the API layer (backend/api/chat.py). Plain Python function,
#   no LangGraph.
#
# Dependencies:
#   - backend.rag.query_parser    : Institution detection
#   - backend.rag.parent_child_retriever : Embedding, filtered search, reranking
#   - backend.rag.context_builder : Context assembly
# =============================================================================

import logging

logger = logging.getLogger(__name__)

REGULATOR_CODE = "RBI"


def institutions_to_search(detected: list[str]) -> list[str]:
    """Return the institution codes to filter on for the detected ones.

    RBI is always added because its rules (e.g. customer liability, KYC)
    apply to every bank and are often the real answer. If only RBI was
    named, the result is just ["RBI"]. An empty input gives an empty list
    (meaning: do not filter).
    """
    if not detected:
        return []
    codes = list(detected)
    if REGULATOR_CODE not in codes:
        codes.append(REGULATOR_CODE)
    return codes


def run_retrieval(
    query: str,
    collection_name: str = "bank_knowledge",
    top_k: int | None = None,
    top_n: int | None = None,
    filters: dict | None = None,
) -> dict:
    """Retrieve evidence for a query, scoped to the institutions it names.

    Args:
        query           : The user's question in natural language.
        collection_name : Qdrant collection to search
                          ("bank_knowledge" or "uploaded_documents").
        top_k           : Number of child chunks to retrieve from Qdrant
                          (initial candidate set). Defaults to
                          settings.RETRIEVAL_INITIAL_TOP_K.
        top_n           : Number of results to keep after cross-encoder
                          reranking. Defaults to settings.RETRIEVAL_TOP_N.
        filters         : Optional metadata filters forwarded to retrieve()
                          (e.g. document_name for uploads). They are AND-ed
                          with the detected-institution filter.

    Returns:
        A dictionary from build_context_from_retrieve() containing:
            - "formatted_context" (str) : Evidence string for the LLM prompt.
            - "sources" (list)          : Source metadata for citations.
            - "query" (str)             : The original query.
        plus:
            - "detected_institutions" (list) : Codes found in the query.
            - "institution_filter_fallback" (bool) : True if the filtered
              search found nothing and the unfiltered retry was used.
    """
    from config import settings
    from backend.rag.context_builder import build_context_from_retrieve
    from backend.rag.query_parser import detect_institutions
    from backend.rag.parent_child_retriever import retrieve_with_parent_context

    retrieve_filters = dict(filters or {})
    detected = detect_institutions(query)

    # Uploaded-document queries are already scoped to one file, and a caller
    # that chose institutions explicitly keeps its own choice.
    caller_scoped = any(
        retrieve_filters.get(key) for key in ("document_name", "institution", "institutions")
    )
    if detected and not caller_scoped:
        retrieve_filters["institutions"] = institutions_to_search(detected)

    logger.info(
        "[retrieval] starting collection=%s detected=%s institutions_filter=%s",
        collection_name, detected, retrieve_filters.get("institutions"),
    )

    retrieval_results = retrieve_with_parent_context(
        query=query,
        collection_name=collection_name,
        top_k=top_k or settings.RETRIEVAL_INITIAL_TOP_K,
        top_n=top_n or settings.RETRIEVAL_TOP_N,
        fallback_without_institution=True,
        **retrieve_filters,
    )
    context = build_context_from_retrieve(retrieval_results)
    context["detected_institutions"] = detected
    context["institution_filter_fallback"] = retrieval_results.get("institution_filter_fallback", False)
    logger.info("[retrieval] complete sources=%d", len(context.get("sources", [])))
    return context

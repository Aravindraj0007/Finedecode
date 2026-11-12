"""Retrieval: find the clauses that answer a question.

run_retrieval() is the one entry point, used by the chat API and the agent:

  1. Scope the search.
     - Uploaded-document questions search only that document.
     - Otherwise the banks / RBI named in the question are detected and the
       search is limited to them plus RBI (RBI rules apply to every bank).
       No bank named -> no institution filter. If the bank filter matches
       nothing, the search is retried once without it.
  2. Embed the query (BAAI/bge-m3) and search the small "child" chunks in
     Qdrant for the top_k nearest.
  3. Rerank those candidates with a cross-encoder and keep the best top_n.
  4. Build the evidence context. Each child stores the text of the larger
     "parent" chunk it was cut from; the LLM reads the parent text.

Callers should call it through the module (search.run_retrieval) so that the
eval harness and tests can patch it in one place.
"""

import logging

from backend.ingestion.embedder import embed_query
from backend.retrieval.context import build_context
from backend.retrieval.filters import build_filter
from backend.retrieval.institutions import detect_institutions
from backend.retrieval.qdrant_store import search_vectors
from backend.retrieval.reranker import rerank_results
from backend.utils.helpers import query_fingerprint
from config import settings

logger = logging.getLogger(__name__)

REGULATOR_CODE = "RBI"

# Minimum cosine similarity for a Qdrant hit. 0.0 keeps every hit: the
# cross-encoder, not the vector score, decides what is relevant.
RETRIEVAL_SCORE_THRESHOLD = 0.0

# A hit without these payload fields cannot be shown or cited, so it is dropped.
_REQUIRED_FIELDS = ("institution", "document_name", "parent_id", "child_id", "parent_text", "child_text")


def institutions_to_search(detected: list[str]) -> list[str]:
    """Institution codes to filter on for the detected ones.

    RBI is always added because its rules (e.g. customer liability, KYC) apply
    to every bank and are often the real answer. An empty input gives an
    empty list (meaning: do not filter).
    """
    if not detected:
        return []
    codes = list(detected)
    if REGULATOR_CODE not in codes:
        codes.append(REGULATOR_CODE)
    return codes


def search_chunks(
    query: str,
    collection_name: str,
    top_k: int,
    top_n: int,
    institutions: list[str] | None = None,
    document_name: str | None = None,
    fallback_without_institution: bool = False,
) -> tuple[list[dict], bool]:
    """Embed -> filtered Qdrant search -> rerank.

    Returns (hits, used_fallback). Hits are flat dicts (payload fields plus
    "score" and "rerank_score"), best first. used_fallback is True when the
    institution filter matched nothing and the unfiltered retry was used.
    """
    query = (query or "").strip()
    if not query:
        raise ValueError("Query must be a non-empty string.")
    if top_k < 1 or top_n < 1:
        raise ValueError(f"top_k and top_n must be positive, got {top_k}, {top_n}")

    query_vector = embed_query(query)
    raw = search_vectors(collection_name=collection_name, query_vector=query_vector, top_k=top_k,
                         query_filter=build_filter(institutions=institutions, document_name=document_name))

    # A bank filter can match nothing (e.g. that bank is not ingested yet).
    # Rather than answer from no evidence, retry once without it.
    used_fallback = False
    if not raw and institutions and fallback_without_institution:
        logger.warning("[retrieval] institution filter %s matched nothing; retrying without it", institutions)
        used_fallback = True
        raw = search_vectors(collection_name=collection_name, query_vector=query_vector, top_k=top_k,
                             query_filter=build_filter(document_name=document_name))

    raw = [hit for hit in raw if hit["score"] >= RETRIEVAL_SCORE_THRESHOLD]
    if raw:
        raw = rerank_results(query, raw, top_n=top_n)

    hits = []
    for hit in raw:
        result = {**hit["payload"], "score": hit["score"], "rerank_score": hit.get("rerank_score")}
        missing = [field for field in _REQUIRED_FIELDS if not result.get(field)]
        if missing:
            logger.warning("[retrieval] dropping hit %s: missing %s", hit.get("id"), missing)
            continue
        hits.append(result)
    logger.info("[retrieval] %d candidates -> %d hits (collection=%s)", top_k, len(hits), collection_name)
    return hits, used_fallback


def run_retrieval(
    query: str,
    collection_name: str = settings.QDRANT_BANK_COLLECTION,
    top_k: int | None = None,
    top_n: int | None = None,
    document_name: str | None = None,
) -> dict:
    """Retrieve evidence for a question.

    Args:
        query           : The (English) question.
        collection_name : "bank_knowledge" or "uploaded_documents".
        top_k           : Qdrant candidates (default RETRIEVAL_INITIAL_TOP_K).
        top_n           : Kept after reranking (default RETRIEVAL_TOP_N).
        document_name   : Restrict to one uploaded document (disables bank scoping).

    Returns:
        build_context() output ("query", "sources", "formatted_context") plus
        "detected_institutions" and "institution_filter_fallback".
    """
    detected = detect_institutions(query)
    # An uploaded document is already the scope; a bank named in it is not a filter.
    institutions = [] if document_name else institutions_to_search(detected)
    # The question itself is not logged at INFO (privacy); see query_fingerprint.
    logger.info("[retrieval] query %s collection=%s detected=%s institutions_filter=%s",
                query_fingerprint(query), collection_name, detected, institutions or None)

    hits, used_fallback = search_chunks(
        query,
        collection_name=collection_name,
        top_k=top_k or settings.RETRIEVAL_INITIAL_TOP_K,
        top_n=top_n or settings.RETRIEVAL_TOP_N,
        institutions=institutions,
        document_name=document_name,
        fallback_without_institution=True,
    )
    context = build_context(query, hits)
    context["detected_institutions"] = detected
    context["institution_filter_fallback"] = used_fallback
    return context

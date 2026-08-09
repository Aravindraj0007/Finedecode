# =============================================================================
# FinDecode - Retrieval Agent
# =============================================================================
# The Retrieval Agent is responsible for finding the most relevant document
# chunks from the Qdrant vector database based on the user's query. It uses
# a parent-child retrieval strategy for high-precision, context-rich results.
#
# Responsibilities:
#
#   1. Metadata Filtering
#      - Apply filters based on bank name, document type, or date range
#        to narrow down the search space before vector similarity search.
#
#   2. Query Embedding
#      - Convert the user's query into a dense vector using BAAI/bge-m3.
#
#   3. Parent-Child Vector Search
#      - Search Qdrant for the top-k most similar CHILD chunks.
#      - For each matched child, retrieve the associated PARENT chunk
#        to preserve broader document context.
#      - Use either "bank_knowledge" or "uploaded_documents" collection
#        depending on the route determined by the request classifier.
#
#   4. Context Construction
#      - Assemble the retrieved parent-child chunk pairs into a structured
#        context string for the Response Agent.
#      - Include source metadata (document name, page number, bank) for
#        citation purposes.
#
# Invocation:
# =============================================================================
# FinDecode - Retrieval Agent
# =============================================================================
# The Retrieval Agent is responsible for finding the most relevant document
# chunks from the Qdrant vector database based on the user's query. It uses
# a parent-child retrieval strategy for high-precision, context-rich results.
#
# Responsibilities:
#
#   1. Metadata Filtering
#      - Apply filters based on bank name, document type, or date range
#        to narrow down the search space before vector similarity search.
#
#   2. Query Embedding
#      - Convert the user's query into a dense vector using BAAI/bge-m3.
#
#   3. Parent-Child Vector Search
#      - Search Qdrant for the top-k most similar CHILD chunks.
#      - For each matched child, retrieve the associated PARENT chunk
#        to preserve broader document context.
#      - Use either "bank_knowledge" or "uploaded_documents" collection
#        depending on the route determined by the request classifier.
#
#   4. Context Construction
#      - Assemble the retrieved parent-child chunk pairs into a structured
#        context string for the Response Agent.
#      - Include source metadata (document name, page number, bank) for
#        citation purposes.
#
# Invocation:
#   The Retrieval Agent is called by the API layer after the rule-based
#   request classifier determines the appropriate retrieval path.
#   It does NOT use LangGraph — it is a plain Python function/class.
#
# Dependencies:
#   - backend.rag.parent_child_retriever : Parent-child retrieval logic
#   - backend.rag.metadata_filter        : Metadata-based filtering
#   - backend.rag.context_builder        : Context assembly
#   - backend.rag.qdrant_manager         : Qdrant client management
#   - backend.ingestion.embedder         : BAAI/bge-m3 query embedding
# =============================================================================



# ---------------------------------------------------------------------------
def run_retrieval(
    query: str,
    collection_name: str = "bank_knowledge",
    top_k: int | None = None,
    top_n: int | None = None,
    filters: dict | None = None,
) -> dict:
    """Run the existing RAG retrieval modules without changing their internals.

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
                          (e.g. institution, source_type, category).

    Returns:
        A dictionary from build_context_from_retrieve() containing:
            - "formatted_context" (str) : Evidence string for the LLM prompt.
            - "sources" (list)          : Source metadata for citations.
            - "query" (str)             : The original query.
    """
    import logging
    from config import settings
    from backend.rag.context_builder import build_context_from_retrieve
    from backend.rag.retriever import retrieve

    logger = logging.getLogger(__name__)
    logger.info("[retrieval] starting collection=%s", collection_name)

    retrieval_results = retrieve(
        query=query,
        collection_name=collection_name,
        top_k=top_k or settings.RETRIEVAL_INITIAL_TOP_K,
        top_n=top_n or settings.RETRIEVAL_TOP_N,
        **(filters or {}),
    )
    context = build_context_from_retrieve(retrieval_results)
    logger.info("[retrieval] complete sources=%d", len(context.get("sources", [])))
    return context

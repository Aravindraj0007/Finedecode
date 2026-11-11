"""Retrieval: find the clauses that answer a question.

    search.py       run_retrieval(): bank detection -> filtered Qdrant search
                    -> cross-encoder rerank -> evidence context
    institutions.py which banks / RBI a question names
    filters.py      Qdrant payload filters (institution, document_name, ...)
    qdrant_store.py embedded Qdrant client and collection operations
    reranker.py     BAAI/bge-reranker-v2-m3 cross-encoder
    context.py      sources list + the numbered SOURCE blocks the LLM reads
"""

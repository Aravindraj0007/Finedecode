# =============================================================================
# FinDecode - RAG Package Initializer
# =============================================================================
# This file marks the backend/rag/ directory as a Python package.
# It contains the Retrieval-Augmented Generation (RAG) components:
#
#   - retriever.py              : Core vector similarity search against Qdrant
#   - parent_child_retriever.py : Parent-child retrieval strategy (search
#                                 child chunks, retrieve parent context)
#   - metadata_filter.py        : Metadata-based filtering for targeted search
#   - context_builder.py        : Assemble parent-child chunk pairs into
#                                 structured LLM context
#   - prompt_builder.py         : Build the final prompt for the LLM
#   - qdrant_manager.py         : Qdrant client connections and collection mgmt
#
# RAG Flow:
#   Query → Filter → Embed → Search Children → Retrieve Parents
#   → Build Context → Build Prompt → LLM Response
# =============================================================================

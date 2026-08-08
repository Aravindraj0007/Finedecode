# =============================================================================
# FinDecode - Chat API Router
# =============================================================================
# This module defines the API endpoints for handling user chat queries.
# It supports two types of queries, routed by the rule-based classifier:
#
#   1. Query Only (General Banking)
#      - The user submits a text query without any file attachment.
#      - The rule-based classifier routes to bank_knowledge retrieval.
#      - The Retrieval Agent searches the pre-indexed bank knowledge base
#        using parent-child retrieval in Qdrant.
#      - The Response Agent generates a grounded answer with citations
#        using Llama-3.3-70b-versatile.
#
#   2. Query + Uploaded Document
#      - The user submits a text query WITH a file attachment.
#      - The rule-based classifier routes to document-specific retrieval.
#      - The uploaded document is processed and its content is available
#        for retrieval via the "uploaded_documents" Qdrant collection.
#      - The Response Agent generates an answer based on the uploaded
#        document's content.
#
# Endpoints:
#   POST /api/chat/query  : Submit a query for RAG-powered response.
#
# Dependencies:
#   - backend.routing.request_classifier : Rule-based request classification
#   - backend.agents.retrieval_agent     : Parent-child retrieval
#   - backend.agents.response_agent      : LLM-powered answer generation
# =============================================================================

from fastapi import APIRouter


# ---------------------------------------------------------------------------
# Create the router instance for chat-related endpoints.
# ---------------------------------------------------------------------------
router = APIRouter()


# ---------------------------------------------------------------------------
# POST /api/chat/query
# ---------------------------------------------------------------------------
# Accepts a user query (with optional file) and returns a grounded answer.
#
# Request Body:
#   - query (str)       : The user's question in natural language.
#   - session_id (str)  : Optional session identifier for context tracking.
#
# Response:
#   - answer (str)      : The generated answer from Llama-3.3-70b-versatile.
#   - sources (list)    : List of source document references / citations.
#   - query_type (str)  : "query_only" or "query_with_document".
# ---------------------------------------------------------------------------
@router.post("/query")
async def chat_query():
    """
    Handle a user chat query through the RAG pipeline.

    Flow:
        1. Rule-based classifier determines request type.
        2. Retrieval Agent searches Qdrant (parent-child retrieval).
        3. Response Agent generates a grounded answer via Llama-3.3-70b.

    TODO: Implement the full query processing pipeline.
    """
    # TODO: Parse request body (query, session_id)
    # TODO: Pass to rule-based request classifier
    # TODO: Route to appropriate Retrieval Agent pipeline
    # TODO: Generate response via Response Agent
    # TODO: Return structured response with answer and citations
    pass

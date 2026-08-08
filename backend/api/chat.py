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

import base64
import binascii

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field, model_validator

from backend.services.sarvam_language import (
    LANGUAGE_PROMPT,
    LanguageDetectionError,
    SarvamLanguageError,
    localize_answer,
    prepare_text_input,
    prepare_voice_input,
    text_to_speech,
)


# ---------------------------------------------------------------------------
# Create the router instance for chat-related endpoints.
# ---------------------------------------------------------------------------
router = APIRouter()


class ChatQueryRequest(BaseModel):
    """Text or base64 audio input; audio responses are optional."""

    query: str | None = Field(default=None, max_length=10_000)
    audio_base64: str | None = None
    audio_filename: str = "audio.wav"
    session_id: str | None = None
    include_audio_response: bool = False

    @model_validator(mode="after")
    def has_one_input(self):
        if bool(self.query and self.query.strip()) == bool(self.audio_base64):
            raise ValueError("Provide exactly one of query or audio_base64.")
        return self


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
async def chat_query(request: ChatQueryRequest):
    """
    Handle a user chat query through the RAG pipeline.

    Flow:
        1. Rule-based classifier determines request type.
        2. Retrieval Agent searches Qdrant (parent-child retrieval).
        3. Response Agent generates a grounded answer via Llama-3.3-70b.

    TODO: Implement the full query processing pipeline.
    """
    try:
        if request.audio_base64:
            try:
                audio_bytes = base64.b64decode(request.audio_base64, validate=True)
            except (binascii.Error, ValueError) as exc:
                raise HTTPException(status_code=422, detail="audio_base64 must be valid base64 audio.") from exc
            prepared = prepare_voice_input(audio_bytes, request.audio_filename)
        else:
            prepared = prepare_text_input(request.query or "")

        # This is deliberately thin orchestration around the existing RAG code.
        from backend.agents.retrieval_agent import run_retrieval
        from backend.agents.response_agent import run_response
        from backend.routing.request_classifier import classify_request

        routing = classify_request(query=prepared.english_text)
        context = run_retrieval(prepared.english_text, collection_name=routing["collection"])
        response = run_response(
            query=prepared.english_text,
            context=context,
            query_type=routing["request_type"],
        )
        answer = localize_answer(response["answer"], prepared.original_language)
        result = {
            "answer": answer,
            "citations": response["citations"],
            "model": response["model"],
            "language": prepared.original_language,
            "query_type": routing["request_type"],
        }
        if request.include_audio_response:
            result["audio_base64"] = base64.b64encode(
                text_to_speech(answer, prepared.original_language)
            ).decode("ascii")
            result["audio_content_type"] = "audio/wav"
        return result
    except LanguageDetectionError:
        return {"answer": LANGUAGE_PROMPT, "needs_language_selection": True}
    except SarvamLanguageError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc
    except HTTPException:
        raise
    except Exception as exc:
        # Do not disguise retrieval/LLM failures as translation failures.
        raise HTTPException(status_code=503, detail=f"RAG pipeline failed: {exc}") from exc

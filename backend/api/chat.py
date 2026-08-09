"""Validated API entry point for FinDecode's cited chat pipeline."""

from __future__ import annotations

import asyncio
import base64
import binascii
import logging
import time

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
from config import settings

logger = logging.getLogger(__name__)
router = APIRouter()
DEFAULT_DISCLAIMER = "These are the clauses we found, not a complete review."


class ChatQueryRequest(BaseModel):
    """One text or voice query, optionally scoped to a previously uploaded PDF."""

    query: str | None = Field(default=None, max_length=10_000)
    audio_base64: str | None = Field(default=None, max_length=20_000_000)
    audio_filename: str = Field(default="audio.wav", max_length=255)
    session_id: str | None = Field(default=None, max_length=128)
    document_name: str | None = Field(default=None, max_length=255)
    include_audio_response: bool = False

    @model_validator(mode="after")
    def has_one_input(self):
        if bool(self.query and self.query.strip()) == bool(self.audio_base64):
            raise ValueError("Provide exactly one of query or audio_base64.")
        return self


class Citation(BaseModel):
    bank: str
    institution: str
    document_name: str
    clause_text: str
    page: int | str


class ChatQueryResponse(BaseModel):
    answer: str
    citations: list[Citation] = []
    disclaimer: str = DEFAULT_DISCLAIMER
    model: str | None = None
    language: str | None = None
    query_type: str | None = None
    no_results: bool = False
    warning: str | None = None
    needs_language_selection: bool = False
    audio_base64: str | None = None
    audio_content_type: str | None = None


def _run_pipeline(request: ChatQueryRequest) -> dict:
    """Synchronous pipeline intentionally run in a worker thread by the route."""
    started = time.perf_counter()
    if request.audio_base64:
        try:
            audio_bytes = base64.b64decode(request.audio_base64, validate=True)
        except (binascii.Error, ValueError) as exc:
            raise HTTPException(status_code=422, detail="audio_base64 must be valid base64 audio.") from exc
        logger.info("[translation] transcribing voice input")
        prepared = prepare_voice_input(audio_bytes, request.audio_filename)
    else:
        logger.info("[translation] preparing text input")
        prepared = prepare_text_input(request.query or "")
    logger.info("[translation] complete in %.2fs", time.perf_counter() - started)

    from backend.agents.retrieval_agent import run_retrieval
    from backend.agents.response_agent import run_response
    from backend.routing.request_classifier import QUERY_WITH_DOCUMENT, classify_request

    routing = classify_request(query=prepared.english_text)
    filters = None
    if request.document_name:
        routing["request_type"] = QUERY_WITH_DOCUMENT
        routing["collection"] = settings.QDRANT_UPLOADED_COLLECTION
        filters = {"document_name": request.document_name}

    retrieval_started = time.perf_counter()
    logger.info("[retrieval] collection=%s", routing["collection"])
    context = run_retrieval(prepared.english_text, collection_name=routing["collection"], filters=filters)
    logger.info("[retrieval] complete in %.2fs", time.perf_counter() - retrieval_started)
    generation_started = time.perf_counter()
    logger.info("[generation] generating cited response")
    response = run_response(query=prepared.english_text, context=context, query_type=routing["request_type"])
    logger.info("[generation] complete in %.2fs", time.perf_counter() - generation_started)

    logger.info("[translation] localizing answer language=%s", prepared.original_language)
    answer = localize_answer(response["answer"], prepared.original_language)
    logger.info("[chat] complete in %.2fs", time.perf_counter() - started)
    result = {
        "answer": answer,
        "citations": response["citations"],
        "disclaimer": response.get("disclaimer", DEFAULT_DISCLAIMER),
        "model": response["model"],
        "language": prepared.original_language,
        "query_type": routing["request_type"],
        "no_results": response.get("no_results", False),
        "warning": response.get("warning"),
    }
    if request.include_audio_response:
        logger.info("[translation] generating spoken response")
        result["audio_base64"] = base64.b64encode(text_to_speech(answer, prepared.original_language)).decode("ascii")
        result["audio_content_type"] = "audio/wav"
    return result


@router.post("/query", response_model=ChatQueryResponse)
async def chat_query(request: ChatQueryRequest) -> ChatQueryResponse:
    """Run translation, retrieval/reranking and answer generation with a deadline."""
    try:
        result = await asyncio.wait_for(
            asyncio.to_thread(_run_pipeline, request), timeout=settings.PIPELINE_TIMEOUT_SECONDS
        )
        return ChatQueryResponse.model_validate(result)
    except asyncio.TimeoutError as exc:
        logger.error("[chat] pipeline timed out after %ss", settings.PIPELINE_TIMEOUT_SECONDS)
        raise HTTPException(status_code=504, detail="The request timed out. Please retry.") from exc
    except LanguageDetectionError:
        return ChatQueryResponse(answer=LANGUAGE_PROMPT, needs_language_selection=True)
    except SarvamLanguageError as exc:
        logger.warning("[translation] Sarvam failure: %s", exc)
        raise HTTPException(status_code=502, detail=f"Language service unavailable: {exc}") from exc
    except HTTPException:
        raise
    except Exception as exc:
        logger.exception("[chat] pipeline failure")
        raise HTTPException(status_code=503, detail="FinDecode could not complete the request. Please retry.") from exc

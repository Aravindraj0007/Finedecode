"""Validated API entry point for FinDecode's cited chat pipeline."""

from __future__ import annotations

import asyncio
import base64
import binascii
import logging
import time
from typing import Literal

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field, field_validator, model_validator

from backend.generation.prompts import DEFAULT_DISCLAIMER, QUERY_ONLY, QUERY_WITH_DOCUMENT
from backend.generation.usage import get_request_usage, start_request_usage
from backend.language.sarvam import (
    LANGUAGE_PROMPT,
    SUPPORTED_LANGUAGES,
    LanguageDetectionError,
    PreparedInput,
    SarvamLanguageError,
    localize_answer,
    prepare_text_input,
    prepare_voice_input,
    text_to_speech,
)
from config import settings

logger = logging.getLogger(__name__)
router = APIRouter()

# User-facing messages. Internal details are logged, never returned.
TIMEOUT_DETAIL = "This is taking longer than usual. Please try again in a minute."
LANGUAGE_DETAIL = "Hindi/Tamil translation is unavailable right now. Please try again, or ask in English."
FAILURE_DETAIL = "Something went wrong while answering. Please try again."
SPEECH_DETAIL = "Spoken audio is unavailable right now. Please try again."
TRANSLATION_FAILED_WARNING = "Translation is unavailable right now, so this answer is in English."
SPEECH_FAILED_WARNING = "Spoken audio is unavailable right now, so this answer has no audio."


class ChatQueryRequest(BaseModel):
    """One text or voice query, optionally scoped to a previously uploaded PDF."""

    query: str | None = Field(default=None, max_length=10_000)
    audio_base64: str | None = Field(default=None, max_length=20_000_000)
    audio_filename: str = Field(default="audio.wav", max_length=255)
    session_id: str | None = Field(default=None, max_length=128)
    document_name: str | None = Field(default=None, max_length=255)
    language: str | None = Field(default=None, description="Optional en-IN, hi-IN, or ta-IN override")
    confirmed_english_text: str | None = Field(default=None, max_length=10_000)
    include_audio_response: bool = False

    @model_validator(mode="after")
    def has_one_input(self):
        provided = sum(bool(value and value.strip()) for value in (self.query, self.audio_base64, self.confirmed_english_text))
        if provided != 1:
            raise ValueError("Provide exactly one of query, audio_base64, or confirmed_english_text.")
        if self.confirmed_english_text and not self.language:
            raise ValueError("language is required with confirmed_english_text.")
        return self

    @field_validator("language")
    @classmethod
    def validates_language_override(cls, value: str | None) -> str | None:
        if value is not None and value not in SUPPORTED_LANGUAGES:
            raise ValueError("language must be en-IN, hi-IN, or ta-IN.")
        return value


class Citation(BaseModel):
    bank: str
    institution: str
    document_name: str
    display_title: str = ""         # readable title; an upload's own file name
    clause_text: str
    page: int | str                 # 1-based page the quoted clause is on
    effective_date: str | None = None  # ISO date, if the document states one
    is_upload: bool = False


class ChatQueryResponse(BaseModel):
    answer: str
    citations: list[Citation] = []
    disclaimer: str = DEFAULT_DISCLAIMER
    model: str | None = None
    language: str | None = None
    query_type: str | None = None
    no_results: bool = False
    warning: str | None = None
    # The English text actually searched: the voice transcript, or the
    # translation of a Hindi/Tamil question.
    understood_question: str | None = None
    needs_language_selection: bool = False
    pending_english_text: str | None = None
    audio_base64: str | None = None
    audio_content_type: str | None = None
    # Per-stage durations in milliseconds; optional so older clients are unaffected.
    timings_ms: dict[str, float] | None = None
    # LLM calls, prompt/completion/total tokens and LLM latency for this request.
    llm_usage: dict | None = None
    # Agent mode only (settings.AGENT_MODE): the agent asks a question back
    # instead of answering, and reports which steps it took.
    needs_clarification: bool = False
    clarifying_question: str | None = None
    agent_trace: list[dict] | None = None


class SpeechRequest(BaseModel):
    text: str = Field(min_length=1, max_length=5000)
    language: Literal["en-IN", "hi-IN", "ta-IN"]


class SpeechResponse(BaseModel):
    audio_base64: str
    audio_content_type: str = "audio/wav"


def _add_warning(result: dict, warning: str) -> None:
    """Append a warning to any warning the answer already has."""
    result["warning"] = f"{result['warning']} {warning}" if result.get("warning") else warning


def _elapsed_ms(started: float) -> float:
    return round((time.perf_counter() - started) * 1000, 1)


def _run_agent_mode(query: str, collection: str, query_type: str, document_name: str | None,
                    timings: dict[str, float]) -> dict:
    """Answer through the LangGraph agent and record its stage timings."""
    from backend.agent import run_agent

    started = time.perf_counter()
    logger.info("[agent] collection=%s", collection)
    response = run_agent(query, collection_name=collection, document_name=document_name, query_type=query_type)
    timings["agent"] = _elapsed_ms(started)
    # Keep the usual retrieval/generation keys (summed over retries) so
    # timings stay comparable with the non-agent pipeline.
    for stage, node in (("retrieval", "retrieve"), ("generation", "generate")):
        timings[stage] = round(sum(step["duration_ms"] for step in response["agent_trace"]
                                   if step["node"] == node), 1)
    logger.info("[agent] complete", extra={"agent_ms": timings["agent"], "llm_calls": response["llm_calls"]})
    return response


def _run_pipeline(request: ChatQueryRequest) -> dict:
    """Synchronous pipeline intentionally run in a worker thread by the route."""
    started = time.perf_counter()
    timings: dict[str, float] = {}
    # Runs in the worker thread, so every LLM call of this request adds to it.
    start_request_usage()
    if request.confirmed_english_text:
        logger.info("[translation] using transcript retained from language confirmation")
        prepared = PreparedInput(
            english_text=request.confirmed_english_text.strip(),
            original_language=request.language or "en-IN",
        )
    elif request.audio_base64:
        try:
            audio_bytes = base64.b64decode(request.audio_base64, validate=True)
        except (binascii.Error, ValueError) as exc:
            raise HTTPException(status_code=422, detail="audio_base64 must be valid base64 audio.") from exc
        logger.info("[translation] transcribing voice input")
        prepared = prepare_voice_input(audio_bytes, request.audio_filename, request.language)
    else:
        logger.info("[translation] preparing text input")
        prepared = prepare_text_input(request.query or "", request.language)
    timings["translation"] = _elapsed_ms(started)
    logger.info("[translation] complete", extra={"translation_ms": timings["translation"]})

    # Imported here so the API starts without loading torch / the models.
    from backend.generation import answer
    from backend.retrieval import search

    # A question about an uploaded file searches only that file; everything
    # else searches the bank knowledge base.
    document_name = request.document_name
    if document_name:
        collection, query_type = settings.QDRANT_UPLOADED_COLLECTION, QUERY_WITH_DOCUMENT
    else:
        collection, query_type = settings.QDRANT_BANK_COLLECTION, QUERY_ONLY

    if settings.AGENT_MODE:
        response = _run_agent_mode(prepared.english_text, collection, query_type, document_name, timings)
    else:
        retrieval_started = time.perf_counter()
        logger.info("[retrieval] collection=%s", collection)
        # Called through the modules so eval/run_eval.py can patch them.
        context = search.run_retrieval(prepared.english_text, collection_name=collection, document_name=document_name)
        timings["retrieval"] = _elapsed_ms(retrieval_started)
        logger.info("[retrieval] complete", extra={"retrieval_ms": timings["retrieval"]})
        generation_started = time.perf_counter()
        logger.info("[generation] generating cited response")
        response = answer.run_response(query=prepared.english_text, context=context, query_type=query_type)
        timings["generation"] = _elapsed_ms(generation_started)
        logger.info("[generation] complete", extra={"generation_ms": timings["generation"]})

    localisation_started = time.perf_counter()
    logger.info("[translation] localizing answer language=%s", prepared.original_language)
    # A checked answer is never thrown away because translation failed:
    # the user gets it in English with a warning instead of an error.
    answer_language = prepared.original_language
    try:
        localized = localize_answer(response["answer"], prepared.original_language)
    except SarvamLanguageError as exc:
        logger.warning("[translation] answer localisation failed: %s", exc)
        localized, answer_language = response["answer"], "en-IN"
    timings["localisation"] = _elapsed_ms(localisation_started)
    result = {
        "answer": localized,
        "citations": response["citations"],
        "disclaimer": response.get("disclaimer", DEFAULT_DISCLAIMER),
        "model": response["model"],
        "language": prepared.original_language,
        "query_type": query_type,
        "no_results": response.get("no_results", False),
        "warning": response.get("warning"),
        "understood_question": prepared.english_text,
        "timings_ms": timings,
        "needs_clarification": response.get("needs_clarification", False),
        # The answer IS the question; use the localised copy.
        "clarifying_question": localized if response.get("needs_clarification") else None,
        "agent_trace": response.get("agent_trace"),
    }
    if answer_language != prepared.original_language:
        _add_warning(result, TRANSLATION_FAILED_WARNING)
    if request.include_audio_response:
        speech_started = time.perf_counter()
        logger.info("[translation] generating spoken response")
        try:
            audio = text_to_speech(localized, answer_language)
            result["audio_base64"] = base64.b64encode(audio).decode("ascii")
            result["audio_content_type"] = "audio/wav"
        except SarvamLanguageError as exc:
            logger.warning("[translation] speech generation failed: %s", exc)
            _add_warning(result, SPEECH_FAILED_WARNING)
        timings["speech"] = _elapsed_ms(speech_started)
    timings["total"] = _elapsed_ms(started)
    result["llm_usage"] = get_request_usage()
    # One summary line with every stage as a separate JSON field.
    logger.info("[chat] complete", extra={**{f"{stage}_ms": value for stage, value in timings.items()},
                                          **(result["llm_usage"] or {})})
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
        raise HTTPException(status_code=504, detail=TIMEOUT_DETAIL) from exc
    except LanguageDetectionError as exc:
        # Typed or spoken: ask which language, then the client resends
        # {query, language} or {confirmed_english_text, language}.
        return ChatQueryResponse(
            answer=LANGUAGE_PROMPT,
            needs_language_selection=True,
            pending_english_text=exc.english_text,
            understood_question=exc.english_text,
        )
    except SarvamLanguageError as exc:
        logger.warning("[translation] Sarvam failure: %s", exc)
        raise HTTPException(status_code=502, detail=LANGUAGE_DETAIL) from exc
    except HTTPException:
        raise
    except Exception as exc:
        logger.exception("[chat] pipeline failure")
        raise HTTPException(status_code=503, detail=FAILURE_DETAIL) from exc


@router.post("/speech", response_model=SpeechResponse)
async def chat_speech(request: SpeechRequest) -> SpeechResponse:
    """Read an answer aloud on demand (Sarvam Bulbul); WAV audio as base64."""
    try:
        audio = await asyncio.to_thread(text_to_speech, request.text, request.language)
    except Exception as exc:
        logger.warning("[speech] generation failed: %s", exc)
        raise HTTPException(status_code=502, detail=SPEECH_DETAIL) from exc
    return SpeechResponse(audio_base64=base64.b64encode(audio).decode("ascii"))

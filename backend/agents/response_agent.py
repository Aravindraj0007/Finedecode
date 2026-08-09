"""Grounded response generation with verified, clause-level citations."""

from __future__ import annotations

import json
import logging
import re
from typing import Any

from config import settings

logger = logging.getLogger(__name__)
DEFAULT_DISCLAIMER = "These are the clauses we found, not a complete review."
NO_RESULTS_ANSWER = "I couldn't find relevant information in the available documents. Please try rephrasing your question or check the official bank document."


def _parse_json_response(raw: str) -> dict[str, Any]:
    """Accept JSON returned directly or inside a Markdown code fence."""
    candidate = raw.strip()
    fenced = re.fullmatch(r"```(?:json)?\s*(.*?)\s*```", candidate, flags=re.DOTALL | re.IGNORECASE)
    if fenced:
        candidate = fenced.group(1)
    parsed = json.loads(candidate)
    if not isinstance(parsed, dict) or not isinstance(parsed.get("answer"), str):
        raise ValueError("LLM response is not the required answer JSON object.")
    return parsed


def _normalise(text: str) -> str:
    return " ".join((text or "").lower().split())


def _verified_citations(citations: Any, sources: list[dict]) -> list[dict]:
    """Keep citations only when their metadata and clause are retrieved evidence."""
    verified: list[dict] = []
    seen: set[tuple[str, str, int, str]] = set()
    for citation in citations if isinstance(citations, list) else []:
        if not isinstance(citation, dict):
            continue
        bank = str(citation.get("bank") or citation.get("institution") or "").strip()
        document_name = str(citation.get("document_name") or "").strip()
        clause_text = str(citation.get("clause_text") or "").strip()
        page = citation.get("page")
        if not bank or not document_name or not clause_text or page is None:
            continue
        matching_source = next((
            source for source in sources
            if source.get("institution") == bank
            and source.get("document_name") == document_name
            and source.get("page") == page
            and _normalise(clause_text) in _normalise(source.get("parent_text", ""))
        ), None)
        if matching_source is None:
            logger.warning("[generation] dropped unverifiable citation: %s / %s p%s", bank, document_name, page)
            continue
        key = (bank, document_name, int(page), _normalise(clause_text))
        if key not in seen:
            seen.add(key)
            verified.append({"bank": bank, "institution": bank, "document_name": document_name, "clause_text": clause_text, "page": page})
    return verified


def _fallback_citations(sources: list[dict]) -> list[dict]:
    """Return retrieved clauses when an LLM fails to emit valid citation JSON."""
    citations: list[dict] = []
    seen: set[tuple[str, str, int, str]] = set()
    for source in sources:
        clause = (source.get("child_text") or "").strip()
        bank, document, page = source.get("institution", ""), source.get("document_name", ""), source.get("page", 0)
        if not clause or not bank or not document:
            continue
        key = (bank, document, page, _normalise(clause))
        if key not in seen:
            seen.add(key)
            citations.append({"bank": bank, "institution": bank, "document_name": document, "clause_text": clause, "page": page})
    return citations


def _is_no_evidence_answer(answer: str) -> bool:
    """Allow an uncited answer only when it explicitly makes no factual claim.

    Citation enforcement remains mandatory for answers drawn from source
    material.  This narrow path handles the model's honest statement that the
    retrieved context does not contain the requested fact.
    """
    normalised = _normalise(answer)
    return any(marker in normalised for marker in (
        "does not provide",
        "doesn't provide",
        "not provided in the context",
        "not in the context",
        "couldn't find",
        "could not find",
        "do not contain",
        "does not contain",
    ))


def run_response(query: str, context: dict, sources: list | None = None, query_type: str = "query_only") -> dict:
    """Generate a JSON answer and expose only source-validated citations."""
    from backend.llm.llama_api_client import generate_response
    from backend.rag.prompt_builder import build_prompt

    context_sources = context.get("sources", []) if context else []
    if not context or not context.get("formatted_context", "").strip():
        logger.info("[generation] no retrieval context")
        return {"answer": NO_RESULTS_ANSWER, "citations": [], "disclaimer": DEFAULT_DISCLAIMER, "model": settings.LLM_MODEL_NAME, "no_results": True}

    logger.info("[generation] building cited response from %d sources", len(context_sources))
    try:
        raw = generate_response(messages=build_prompt(query=query, context=context, query_type=query_type))
    except Exception:
        # Retrieval has already supplied verified clauses. Do not discard them
        # merely because an external summarisation provider is unavailable.
        logger.exception("[generation] LLM unavailable; returning cited evidence fallback")
        return {
            "answer": "I couldn't generate a summary right now, but I found these relevant clauses in the available documents.",
            "citations": _fallback_citations(context_sources),
            "disclaimer": DEFAULT_DISCLAIMER,
            "model": settings.LLM_MODEL_NAME,
            "no_results": False,
            "warning": "The answer-summary service is temporarily unavailable; the source clauses below are still retrieved and verified.",
        }
    try:
        generated = _parse_json_response(raw)
        citations = _verified_citations(generated.get("citations"), context_sources)
        if not citations:
            if _is_no_evidence_answer(generated["answer"]):
                return {
                    "answer": generated["answer"].strip(),
                    "citations": [],
                    "disclaimer": DEFAULT_DISCLAIMER,
                    "model": settings.LLM_MODEL_NAME,
                    "no_results": True,
                }
            raise ValueError("LLM returned no verifiable citations")
        answer = generated["answer"].strip()
        disclaimer = str(generated.get("disclaimer") or DEFAULT_DISCLAIMER).strip()
    except (ValueError, TypeError, json.JSONDecodeError) as exc:
        logger.warning("[generation] invalid structured response; returning safe evidence fallback: %s", exc)
        answer, citations, disclaimer = "I found the following relevant clauses in the available documents.", _fallback_citations(context_sources), DEFAULT_DISCLAIMER

    return {"answer": answer, "citations": citations, "disclaimer": disclaimer, "model": settings.LLM_MODEL_NAME, "no_results": False}

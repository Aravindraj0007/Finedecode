"""Grounded response generation with verified, clause-level citations.

Page convention: sources store the 0-based page index from ingestion. The
prompt shows page + 1 (the number a reader sees in the PDF viewer), the LLM
cites that number, and every citation returned to the API carries that
1-based page. Verification therefore compares the cited page with
source page + 1.

Outcomes of run_response:
- verified answer         : no_results=False, citations checked against sources.
- documents lack answer   : no_results=True, no citations (LLM said so, or the
                            relevance gate skipped the LLM).
- invalid/unverifiable    : no_results=True, no citations, a clear "couldn't
                            verify" message (reason is logged, nothing dumped).
- LLM API unavailable     : no_results=False, retrieved clauses shown, clearly
                            labelled as unverified search results + warning.
"""

from __future__ import annotations

import json
import logging
import re
from typing import Any

from backend.rag.context_builder import display_page
from config import settings

logger = logging.getLogger(__name__)
DEFAULT_DISCLAIMER = "These are the clauses we found, not a complete review."
NO_RESULTS_ANSWER = "I couldn't find relevant information in the available documents. Please try rephrasing your question or check the official bank document."
UNVERIFIED_ANSWER = "I couldn't produce a verified answer from the documents. Please try rephrasing your question or check the official bank document."
LLM_DOWN_ANSWER = "I couldn't generate an answer right now. These are the closest matching clauses from a search of the documents; they are unverified and may not answer your question."
LLM_DOWN_WARNING = "The answer service is temporarily unavailable. The clauses below are unverified search results, not a checked answer."

# Fallback for when the model omits "answer_found": phrases that mean
# "the documents don't say".
_NO_EVIDENCE_PHRASES = (
    "does not provide",
    "doesn't provide",
    "do not provide",
    "not provided in the",
    "not in the context",
    "not available in the provided",
    "not mentioned in the",
    "no information",
    "couldn't find",
    "could not find",
    "cannot find",
    "can't find",
    "do not contain",
    "does not contain",
    "doesn't contain",
    "don't have information",
    "do not have information",
)


def _result(answer: str, citations: list[dict], no_results: bool,
            disclaimer: str = DEFAULT_DISCLAIMER, warning: str | None = None) -> dict:
    """Build the response dict consumed by the chat API."""
    result = {
        "answer": answer,
        "citations": citations,
        "disclaimer": disclaimer,
        "model": settings.LLM_MODEL_NAME,
        "no_results": no_results,
    }
    if warning:
        result["warning"] = warning
    return result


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


def _page_matches(cited_page: Any, source_page: Any) -> bool:
    """The LLM cites the 1-based page shown in the prompt; sources are 0-based."""
    try:
        return int(cited_page) == int(source_page) + 1
    except (TypeError, ValueError):
        return False


def _verified_citations(citations: Any, sources: list[dict]) -> list[dict]:
    """Keep citations only when their metadata and clause are retrieved evidence.

    Returned citations carry the 1-based (human) page number.
    """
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
            and _page_matches(page, source.get("page"))
            and _normalise(clause_text) in _normalise(source.get("parent_text", ""))
        ), None)
        if matching_source is None:
            logger.warning("[generation] dropped unverifiable citation: %s / %s p%s", bank, document_name, page)
            continue
        human_page = display_page(matching_source.get("page"))
        key = (bank, document_name, human_page, _normalise(clause_text))
        if key not in seen:
            seen.add(key)
            verified.append({"bank": bank, "institution": bank, "document_name": document_name,
                             "clause_text": clause_text, "page": human_page})
    return verified


def _search_result_citations(sources: list[dict]) -> list[dict]:
    """Retrieved clauses shown (as unverified search results) when the LLM is down."""
    citations: list[dict] = []
    seen: set[tuple[str, str, Any, str]] = set()
    for source in sources:
        clause = (source.get("child_text") or "").strip()
        bank, document = source.get("institution", ""), source.get("document_name", "")
        page = display_page(source.get("page", 0))
        if not clause or not bank or not document:
            continue
        key = (bank, document, page, _normalise(clause))
        if key not in seen:
            seen.add(key)
            citations.append({"bank": bank, "institution": bank, "document_name": document, "clause_text": clause, "page": page})
    return citations


def _is_no_evidence_answer(answer: str) -> bool:
    """True when the answer text says the documents don't contain the fact.

    Only used when the model omits the explicit "answer_found" flag.
    """
    normalised = _normalise(answer)
    return any(phrase in normalised for phrase in _NO_EVIDENCE_PHRASES)


def _below_relevance_gate(sources: list[dict]) -> bool:
    """True when MIN_RERANK_SCORE is set and every reranked source is below it."""
    threshold = settings.MIN_RERANK_SCORE
    if threshold is None:
        return False
    scores = [s["rerank_score"] for s in sources if s.get("rerank_score") is not None]
    # Without rerank scores (reranker off) there is nothing to gate on.
    return bool(scores) and all(score < threshold for score in scores)


def run_response(query: str, context: dict, sources: list | None = None, query_type: str = "query_only") -> dict:
    """Generate a JSON answer and expose only source-validated citations."""
    from backend.llm.llama_api_client import generate_response
    from backend.rag.prompt_builder import build_prompt

    context_sources = context.get("sources", []) if context else []
    if not context or not context.get("formatted_context", "").strip():
        logger.info("[generation] no retrieval context")
        return _result(NO_RESULTS_ANSWER, [], no_results=True)

    if _below_relevance_gate(context_sources):
        logger.info("[generation] all rerank scores below MIN_RERANK_SCORE=%s; skipping LLM",
                    settings.MIN_RERANK_SCORE)
        return _result(NO_RESULTS_ANSWER, [], no_results=True)

    logger.info("[generation] building cited response from %d sources", len(context_sources))
    try:
        raw = generate_response(messages=build_prompt(query=query, context=context, query_type=query_type))
    except Exception:
        # Degraded mode: the search results are still useful, but they were
        # never checked against the question, so label them as unverified.
        logger.exception("[generation] LLM unavailable; returning unverified search results")
        return _result(LLM_DOWN_ANSWER, _search_result_citations(context_sources),
                       no_results=False, warning=LLM_DOWN_WARNING)

    try:
        generated = _parse_json_response(raw)
    except (ValueError, TypeError, json.JSONDecodeError) as exc:
        logger.warning("[generation] invalid JSON from LLM; refusing: %s", exc)
        return _result(UNVERIFIED_ANSWER, [], no_results=True)

    answer = generated["answer"].strip()
    citations = _verified_citations(generated.get("citations"), context_sources)
    answer_found = generated.get("answer_found")
    if not isinstance(answer_found, bool):
        answer_found = None  # missing or malformed flag: fall back to the phrase check

    if answer_found is False or (answer_found is None and not citations and _is_no_evidence_answer(answer)):
        logger.info("[generation] LLM reports the documents do not contain the answer")
        return _result(NO_RESULTS_ANSWER, [], no_results=True)

    if not citations:
        logger.warning("[generation] answer had no verifiable citations; refusing")
        return _result(UNVERIFIED_ANSWER, [], no_results=True)

    disclaimer = str(generated.get("disclaimer") or DEFAULT_DISCLAIMER).strip()
    return _result(answer, citations, no_results=False, disclaimer=disclaimer)

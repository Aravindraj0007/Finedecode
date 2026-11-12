"""Grounded response generation with verified, clause-level citations.

Page convention: sources store 0-based page indexes from ingestion. The
prompt shows 1-based pages (the number a reader sees in the PDF viewer) for
the whole parent block the LLM reads, e.g. "Pages: 4–5". A cited page is
accepted if it lies in that span. The page returned to the API is the page of
the retrieved child chunk that contains the quoted clause, because the child
is the smaller, more precise piece; if no single child contains it, the cited
page (already checked to be in the span) is used.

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

import logging
from typing import Any

from backend.generation import llm_client
from backend.generation.prompts import DEFAULT_DISCLAIMER, QUERY_ONLY, build_prompt
from backend.retrieval.context import display_page
from backend.retrieval.titles import UPLOADED_INSTITUTION, display_title
from config import settings

logger = logging.getLogger(__name__)
NO_RESULTS_ANSWER = (
    "I couldn't find this in the documents I have. My documents cover only some products of each bank, "
    "so this may simply not be included. Please check the bank's official service-charges page or ask "
    "its customer care. If you have the bank's document as a PDF, you can attach it here."
)
UNVERIFIED_ANSWER = (
    "I found related pages but couldn't confirm an exact answer from them, so I won't guess. "
    "Try asking more specifically (bank, account type, the charge name), or check with the bank."
)
LLM_DOWN_ANSWER = "I couldn't generate an answer right now. These are the closest matching clauses from a search of the documents; they are unverified and may not answer your question."
LLM_RATE_LIMIT_WARNING = ("The answer service has reached its usage limit for now. These are unverified "
                          "search results; please try again later.")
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


def _result(answer: str, citations: list[dict], no_results: bool, warning: str | None = None) -> dict:
    """Build the response dict consumed by the chat API."""
    result = {
        "answer": answer,
        "citations": citations,
        "disclaimer": DEFAULT_DISCLAIMER,
        "model": settings.LLM_MODEL_NAME,
        "no_results": no_results,
    }
    if warning:
        result["warning"] = warning
    return result


def _parse_answer_json(raw: str) -> dict[str, Any]:
    """The answer JSON object; raises ValueError if it is malformed."""
    parsed = llm_client.parse_json_object(raw)
    if not isinstance(parsed.get("answer"), str):
        raise ValueError("LLM response has no string 'answer' field.")
    return parsed


def _normalise(text: str) -> str:
    return " ".join((text or "").lower().split())


def _page_number(page: Any) -> int | None:
    try:
        return int(page)
    except (TypeError, ValueError):
        return None


def _page_in_parent_span(cited_page: Any, source: dict) -> bool:
    """The cited (1-based) page lies within the parent block the LLM was shown."""
    cited = _page_number(cited_page)
    first = _page_number(source.get("parent_page", source.get("page")))
    last = _page_number(source.get("parent_page_end", source.get("page_end", source.get("page"))))
    if cited is None or first is None:
        return False
    return first + 1 <= cited <= (last if last is not None else first) + 1


def _clause_page(clause_text: str, cited_page: Any, matching_source: dict, sources: list[dict]) -> int:
    """The 1-based page of the retrieved child chunk that contains the clause.

    A child that itself runs across two pages cannot say which one; then the
    cited page is kept if it is inside the child's span. With no containing
    child, the cited page (already checked against the parent span) is used.
    """
    clause = _normalise(clause_text)
    cited = _page_number(cited_page)
    for source in sources:
        if (source.get("document_name") == matching_source.get("document_name")
                and source.get("parent_id") == matching_source.get("parent_id")
                and clause in _normalise(source.get("child_text", ""))):
            first = _page_number(source.get("page"))
            last = _page_number(source.get("page_end", source.get("page")))
            if first is None:
                break
            if last is not None and first + 1 <= cited <= last + 1:
                return cited
            return first + 1
    return cited


def _citation(source: dict, clause_text: str, page: Any) -> dict:
    """One citation in the shape the API returns (see chat.Citation)."""
    institution = source.get("institution", "")
    document_name = source.get("document_name", "")
    return {
        "bank": institution,
        "institution": institution,
        "document_name": document_name,
        "display_title": display_title(document_name, institution),
        "clause_text": clause_text,
        "page": page,
        "effective_date": source.get("effective_date"),
        "is_upload": institution == UPLOADED_INSTITUTION,
    }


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
            and _page_in_parent_span(page, source)
            and _normalise(clause_text) in _normalise(source.get("parent_text", ""))
        ), None)
        if matching_source is None:
            logger.warning("[generation] dropped unverifiable citation: %s / %s p%s", bank, document_name, page)
            continue
        human_page = _clause_page(clause_text, page, matching_source, sources)
        key = (bank, document_name, human_page, _normalise(clause_text))
        if key not in seen:
            seen.add(key)
            verified.append(_citation(matching_source, clause_text, human_page))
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
            citations.append(_citation(source, clause, page))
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


def run_response(query: str, context: dict, query_type: str = QUERY_ONLY) -> dict:
    """Generate a JSON answer and expose only source-validated citations.

    Callers should call it through the module (answer.run_response) so the
    eval harness and tests can patch it in one place.
    """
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
        raw = llm_client.generate_response(messages=build_prompt(query=query, context=context, query_type=query_type))
    except llm_client.LLMRateLimitError:
        logger.error("[generation] LLM usage limit reached; returning unverified search results")
        return _result(LLM_DOWN_ANSWER, _search_result_citations(context_sources),
                       no_results=False, warning=LLM_RATE_LIMIT_WARNING)
    except Exception:
        # Degraded mode: the search results are still useful, but they were
        # never checked against the question, so label them as unverified.
        logger.exception("[generation] LLM unavailable; returning unverified search results")
        return _result(LLM_DOWN_ANSWER, _search_result_citations(context_sources),
                       no_results=False, warning=LLM_DOWN_WARNING)

    try:
        generated = _parse_answer_json(raw)
    except ValueError as exc:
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

    # The disclaimer is fixed wording, not model output, so it is always exact.
    return _result(answer, citations, no_results=False)

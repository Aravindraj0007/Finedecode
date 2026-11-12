"""FinDecode agent: a small LangGraph StateGraph around retrieval and answering.

    analyse_query --(out of scope / needs clarification)--> END
          |
       retrieve <------------------- rewrite_query
          |                               ^
    grade_evidence --(weak, no retry yet)-+
          |
       generate --> verify_answer --> END

Each node is a plain function: it reads the state and returns only the keys
it changes. search.run_retrieval and answer.run_response do the heavy
lifting; the graph adds three cheap LLM decisions around them (see
docs/AGENT.md).

Retrieval and generation are called through their modules
(search.run_retrieval, not an imported name) so code that patches those
module attributes, such as eval/run_eval.py and the tests, still sees every
call.
"""

from __future__ import annotations

import logging
import operator
import re
import time
from functools import lru_cache
from typing import Annotated, Any, TypedDict

from backend.agent import prompts
from backend.generation import answer, llm_client
from backend.generation.prompts import DEFAULT_DISCLAIMER, QUERY_ONLY, QUERY_WITH_DOCUMENT, neutralise_document_tags
from backend.retrieval import search
from backend.retrieval.institutions import detect_institutions
from backend.utils.helpers import query_fingerprint
from config import settings

logger = logging.getLogger(__name__)

OUT_OF_SCOPE_ANSWER = (
    "I can only answer questions about Indian banking products, charges and rules "
    "from the bank and RBI documents I have. Please ask a banking question."
)
# Same wording as an unverifiable answer from answer.run_response.
NOT_VERIFIED_ANSWER = answer.UNVERIFIED_ANSWER
PARTLY_VERIFIED_WARNING = (
    "Part of this answer could not be matched to the quoted text. Please confirm these details with the bank:"
)
# The verifier's claims are raw model text; show at most this much of them.
MAX_FLAGGED_CLAIMS_CHARS = 200
MAX_RETRIES = 1

# Words too common to show that a source is about the question (used only by
# the lexical fallback when there are no rerank scores).
_STOPWORDS = {
    "what", "which", "when", "where", "does", "have", "with", "from", "that", "this",
    "there", "their", "about", "into", "your", "will", "would", "should", "could",
    "bank", "banks", "much", "many", "they", "them", "than", "then", "also",
}


class AgentState(TypedDict, total=False):
    # Inputs
    query: str               # original (English) question; used for the answer
    collection_name: str
    document_name: str | None   # set for questions about an uploaded PDF
    query_type: str
    # Working values
    search_query: str        # what retrieval searches for (may be rewritten)
    context: dict            # latest run_retrieval output
    evidence_ok: bool
    retries: int
    query_changed: bool      # did rewrite_query produce a new search query?
    response: dict           # run_response-shaped result
    # Appended to by every node (operator.add merges each node's update).
    trace: Annotated[list[dict], operator.add]
    llm_calls: Annotated[int, operator.add]


# --------------------------------------------------------------------------
# Helpers
# --------------------------------------------------------------------------
def _trace(node: str, started: float, decision: str) -> list[dict]:
    """One trace entry, returned as a list so the operator.add reducer appends it.

    The trace is returned to the client and logged at INFO, so `decision` is a
    short category and never contains the user's question or its rewrite
    (those are logged at DEBUG only).
    """
    duration_ms = round((time.perf_counter() - started) * 1000, 1)
    logger.info("[agent] %s: %s (%.1f ms)", node, decision, duration_ms)
    return [{"node": node, "decision": decision, "duration_ms": duration_ms}]


def _ask_json(system: str, user: str) -> dict[str, Any]:
    """One LLM call that must return a JSON object. Raises on any failure."""
    raw = llm_client.generate_response(
        messages=[{"role": "system", "content": system}, {"role": "user", "content": user}],
        temperature=0.0,  # decisions, not prose: keep them repeatable
    )
    return llm_client.parse_json_object(raw)


def _safe_search_query(original: str, candidate: Any) -> str:
    """Use the LLM's search query unless it is empty or changes the banks named.

    Retrieval filters on the banks named in the search text, so a rewrite that
    loses "SBI" would silently widen the search to every bank, and one that
    adds a bank would narrow it to a bank the user never asked about. The sets
    of detected institutions must therefore be equal.
    """
    if not isinstance(candidate, str) or not candidate.strip():
        return original
    if set(detect_institutions(original)) != set(detect_institutions(candidate)):
        logger.info("[agent] rewritten query changed the banks named; using the original")
        return original
    return candidate.strip()


def _top_rerank_score(sources: list[dict]) -> float | None:
    scores = [s["rerank_score"] for s in sources if s.get("rerank_score") is not None]
    return max(scores) if scores else None


def _content_words(text: str) -> set[str]:
    return {w for w in re.findall(r"[a-z0-9]+", text.lower()) if len(w) > 3 and w not in _STOPWORDS}


# A number as written in an answer or clause: 1000, 1,000, 7.60, 01.04 ...
# Currency signs, "%" and units ("days") are ignored: only the digits must match.
_NUMBER = re.compile(r"\d[\d,]*(?:\.\d+)?")


def _numbers(text: str) -> set[str]:
    """Numbers in text, normalised so "Rs. 1,000.00", "₹1000" and "1000" are equal."""
    found = set()
    for raw in _NUMBER.findall(text or ""):
        number = raw.replace(",", "")
        if "." in number:
            number = number.rstrip("0").rstrip(".")
        found.add(number)
    return found


def missing_numbers(answer_text: str, clauses: list[str], question: str = "",
                    evidence: list[str] | None = None) -> list[str]:
    """Numbers in the answer found nowhere in the question or the evidence (sorted).

    Deterministic, no LLM: a fee, rate, limit or period in the answer must come
    from the retrieved evidence. Numbers the user wrote in the question (e.g. a
    date like "1 February 2025") are allowed too. The retrieved evidence counts,
    not only the quoted clauses: answers often add a figure from the same page
    ("first 5 transactions free") that the short quote leaves out. An empty
    list means the check passed. It still catches invented figures; it cannot
    catch a real figure attached to the wrong item (eval question A10).
    """
    allowed = _numbers(question)
    for text in [*clauses, *(evidence or [])]:
        allowed |= _numbers(text)
    return sorted(_numbers(answer_text) - allowed)


def _partly_verified_warning(claims: list[str]) -> str:
    """The warning for minor unsupported claims, with the claims cut to 200 chars."""
    details = "; ".join(claims)
    if len(details) > MAX_FLAGGED_CLAIMS_CHARS:
        details = details[: MAX_FLAGGED_CLAIMS_CHARS - 3].rstrip() + "..."
    return f"{PARTLY_VERIFIED_WARNING} {details}"


def _base_response(answer: str, no_results: bool) -> dict:
    """Same keys as run_response results, for answers the agent makes itself."""
    return {
        "answer": answer,
        "citations": [],
        "disclaimer": DEFAULT_DISCLAIMER,
        "model": settings.LLM_MODEL_NAME,
        "no_results": no_results,
    }


def _refusal(response: dict) -> dict:
    """The "couldn't verify" answer that replaces an unsupported one."""
    return {**_base_response(NOT_VERIFIED_ANSWER, no_results=True),
            "disclaimer": response.get("disclaimer", DEFAULT_DISCLAIMER)}


# --------------------------------------------------------------------------
# Nodes
# --------------------------------------------------------------------------
def analyse_query(state: AgentState) -> dict:
    """Reject off-topic questions, ask about truly ambiguous ones, and write a search query."""
    started = time.perf_counter()
    query = state["query"]
    is_document_query = state.get("query_type") == QUERY_WITH_DOCUMENT
    user = prompts.ANALYSE_USER.format(query=query)
    if is_document_query:
        user += prompts.ANALYSE_DOCUMENT_NOTE
    try:
        result = _ask_json(prompts.ANALYSE_SYSTEM, user)
    except Exception as exc:  # noqa: BLE001 - this step must never block an answer
        logger.warning("[agent] analyse_query failed (%s); using the original query", exc)
        return {"search_query": query, "llm_calls": 1,
                "trace": _trace("analyse_query", started, "fallback: original query")}

    # Only an explicit false rejects: a malformed field means "proceed".
    if result.get("in_scope") is False:
        return {"response": _base_response(OUT_OF_SCOPE_ANSWER, no_results=True), "llm_calls": 1,
                "trace": _trace("analyse_query", started, "out_of_scope")}

    question = result.get("clarifying_question")
    if (result.get("needs_clarification") is True and not is_document_query
            and isinstance(question, str) and question.strip()):
        response = _base_response(question.strip(), no_results=False)
        response.update(needs_clarification=True, clarifying_question=question.strip())
        return {"response": response, "llm_calls": 1,
                "trace": _trace("analyse_query", started, "needs_clarification")}

    search_query = _safe_search_query(query, result.get("search_query"))
    logger.debug("[agent] search query: %r", search_query)
    logger.info("[agent] search query %s", query_fingerprint(search_query))
    decision = "proceed: rewritten query" if search_query != query else "proceed: original query"
    return {"search_query": search_query, "llm_calls": 1,
            "trace": _trace("analyse_query", started, decision)}


def retrieve(state: AgentState) -> dict:
    """Search with the current search query (bank filtering and reranking happen inside)."""
    started = time.perf_counter()
    context = search.run_retrieval(
        state["search_query"], collection_name=state["collection_name"], document_name=state.get("document_name"),
    )
    sources = context.get("sources", [])
    top = _top_rerank_score(sources)
    top_text = "n/a" if top is None else f"{top:.3f}"
    return {"context": context,
            "trace": _trace("retrieve", started, f"{len(sources)} sources, top rerank {top_text}")}


def grade_evidence(state: AgentState) -> dict:
    """Cheap, no-LLM check of whether the retrieved evidence looks relevant.

    With rerank scores: the best score must reach AGENT_WEAK_EVIDENCE_SCORE.
    Without them (reranker off): at least one content word of the search query
    must appear in the retrieved text.
    """
    started = time.perf_counter()
    context = state.get("context") or {}
    sources = context.get("sources", [])
    top = _top_rerank_score(sources)
    if not sources or not context.get("formatted_context", "").strip():
        ok, reason = False, "no evidence"
    elif top is not None:
        ok = top >= settings.AGENT_WEAK_EVIDENCE_SCORE
        reason = f"top rerank {top:.3f} vs {settings.AGENT_WEAK_EVIDENCE_SCORE}"
    else:
        evidence_words = _content_words(" ".join(s.get("parent_text", "") for s in sources))
        ok = bool(_content_words(state["search_query"]) & evidence_words)
        reason = "lexical overlap" if ok else "no lexical overlap"
    return {"evidence_ok": ok,
            "trace": _trace("grade_evidence", started, f"{'sufficient' if ok else 'weak'}: {reason}")}


def rewrite_query(state: AgentState) -> dict:
    """Try different wording once. Keeps the old query if the LLM call fails."""
    started = time.perf_counter()
    old = state["search_query"]
    try:
        result = _ask_json(prompts.REWRITE_SYSTEM,
                           prompts.REWRITE_USER.format(query=state["query"], search_query=old))
        new = _safe_search_query(state["query"], result.get("search_query"))
    except Exception as exc:  # noqa: BLE001
        logger.warning("[agent] rewrite_query failed (%s); keeping the current evidence", exc)
        new = old
    logger.debug("[agent] rewritten search query: %r", new)
    decision = "retry with rewritten query" if new != old else "no new query; keep evidence"
    return {"search_query": new, "query_changed": new != old, "retries": state.get("retries", 0) + 1,
            "llm_calls": 1, "trace": _trace("rewrite_query", started, decision)}


def generate(state: AgentState) -> dict:
    """Answer the ORIGINAL question from the latest evidence (citations checked inside)."""
    started = time.perf_counter()
    context = state.get("context") or {}
    response = answer.run_response(
        query=state["query"], context=context, query_type=state.get("query_type", QUERY_ONLY),
    )
    # Approximate: run_response calls the LLM whenever there is context, unless
    # the optional MIN_RERANK_SCORE gate skips it.
    calls = 1 if context.get("formatted_context", "").strip() else 0
    outcome = "no_results" if response.get("no_results") else "answer"
    if response.get("warning"):
        outcome = "degraded: " + outcome
    return {"response": response, "llm_calls": calls, "trace": _trace("generate", started, outcome)}


def verify_answer(state: AgentState) -> dict:
    """Check the answer against its evidence: numbers first, then the LLM verifier.

    1. Deterministic number check (no LLM): every number in the answer
       (amount, rate, limit, period) must appear in the question or the
       retrieved evidence. A missing number counts as an unsupported main
       claim -> refusal.
    2. LLM verifier, only if step 1 passed and AGENT_LLM_VERIFY is on:
    - main point unsupported (supported=false) -> replace with a "couldn't
      verify" refusal and no citations;
    - main point supported but some details not -> keep the answer and
      citations, add a warning naming those details;
    - verifier fails or returns malformed JSON -> keep the answer unchanged
      (its citations were already checked word-for-word by run_response).
    Refusals, degraded (LLM-down) answers and uncited answers are not checked.
    """
    started = time.perf_counter()
    response = state["response"]
    if response.get("no_results") or response.get("warning") or not response.get("citations"):
        return {"trace": _trace("verify_answer", started, "skipped")}

    evidence = [s.get("parent_text", "") for s in state.get("context", {}).get("sources", [])]
    missing = missing_numbers(response["answer"], [c["clause_text"] for c in response["citations"]],
                              question=state["query"], evidence=evidence)
    if missing:
        return {"response": _refusal(response),
                "trace": _trace("verify_answer", started, f"numbers not in cited clauses {missing}; refused")}
    if not settings.AGENT_LLM_VERIFY:
        return {"trace": _trace("verify_answer", started, "numbers ok; LLM verifier off")}

    clauses = "\n".join(f"- {c['clause_text']}" for c in response["citations"])
    user = prompts.VERIFY_USER.format(
        query=state["query"],
        answer=response["answer"],
        clauses=neutralise_document_tags(clauses),
        documents=neutralise_document_tags(state["context"].get("formatted_context", "")),
    )
    try:
        result = _ask_json(prompts.VERIFY_SYSTEM, user)
        supported = result.get("supported")
        if not isinstance(supported, bool):
            raise ValueError("missing 'supported' flag")
    except Exception as exc:  # noqa: BLE001
        logger.warning("[agent] verify_answer failed (%s); keeping the cited answer", exc)
        return {"llm_calls": 1, "trace": _trace("verify_answer", started, "verifier unavailable; kept")}

    claims = [str(c).strip() for c in result.get("unsupported_claims") or [] if str(c).strip()]
    if not supported:
        return {"response": _refusal(response), "llm_calls": 1,
                "trace": _trace("verify_answer", started, f"main claim unsupported; refused ({len(claims)} claims)")}
    if claims:
        flagged = {**response, "warning": _partly_verified_warning(claims)}
        return {"response": flagged, "llm_calls": 1,
                "trace": _trace("verify_answer", started, f"supported; {len(claims)} minor claims flagged")}
    return {"llm_calls": 1, "trace": _trace("verify_answer", started, "supported")}


# --------------------------------------------------------------------------
# Edges
# --------------------------------------------------------------------------
def after_analysis(state: AgentState) -> str:
    # analyse_query sets a response only when it answers by itself.
    return "end" if "response" in state else "retrieve"


def after_grading(state: AgentState) -> str:
    if state["evidence_ok"] or state.get("retries", 0) >= MAX_RETRIES:
        # Still weak after the retry: generate anyway; the response agent can
        # say "not found", and MIN_RERANK_SCORE (if set) refuses inside it.
        return "generate"
    return "rewrite_query"


def after_rewrite(state: AgentState) -> str:
    # Re-searching with an unchanged query would return the same evidence.
    return "retrieve" if state["query_changed"] else "generate"


@lru_cache(maxsize=1)
def build_graph():
    """Compile the graph once; compiled graphs are safe to reuse across requests."""
    # Imported here so the default (AGENT_MODE off) path never loads LangGraph.
    from langgraph.graph import END, START, StateGraph

    graph = StateGraph(AgentState)
    graph.add_node("analyse_query", analyse_query)
    graph.add_node("retrieve", retrieve)
    graph.add_node("grade_evidence", grade_evidence)
    graph.add_node("rewrite_query", rewrite_query)
    graph.add_node("generate", generate)
    graph.add_node("verify_answer", verify_answer)

    graph.add_edge(START, "analyse_query")
    graph.add_conditional_edges("analyse_query", after_analysis, {"retrieve": "retrieve", "end": END})
    graph.add_edge("retrieve", "grade_evidence")
    graph.add_conditional_edges("grade_evidence", after_grading, ["generate", "rewrite_query"])
    graph.add_conditional_edges("rewrite_query", after_rewrite, ["retrieve", "generate"])
    graph.add_edge("generate", "verify_answer")
    graph.add_edge("verify_answer", END)
    return graph.compile()


def run_agent(query: str, *, collection_name: str, document_name: str | None, query_type: str) -> dict:
    """Run the agent and return a run_response-shaped dict plus agent metadata.

    Extra keys: needs_clarification, clarifying_question, agent_trace
    (list of {node, decision, duration_ms}) and llm_calls.
    """
    final = build_graph().invoke({
        "query": query,
        "collection_name": collection_name,
        "document_name": document_name,
        "query_type": query_type,
        "search_query": query,
        "retries": 0,
        "trace": [],
        "llm_calls": 0,
    })
    result = dict(final["response"])
    result.setdefault("needs_clarification", False)
    result.setdefault("clarifying_question", None)
    result["agent_trace"] = final["trace"]
    result["llm_calls"] = final["llm_calls"]
    return result

"""Offline tests for the LangGraph agent (backend/agent).

The LLM, retrieval and answer steps are all mocked: no models, no network.
Graph tests need an importable LangGraph; node-level tests do not.
"""

import json
import unittest
from unittest.mock import patch

from fastapi.testclient import TestClient

from backend.agent import graph
from config import settings

try:
    import langgraph.graph  # noqa: F401

    LANGGRAPH_ERROR = None
except Exception as exc:  # noqa: BLE001 - e.g. an incompatible langgraph-checkpoint
    LANGGRAPH_ERROR = exc

needs_langgraph = unittest.skipIf(LANGGRAPH_ERROR is not None, f"LangGraph not importable: {LANGGRAPH_ERROR!r}")

LLM = "backend.generation.llm_client.generate_response"
RETRIEVAL = "backend.retrieval.search.run_retrieval"
RESPONSE = "backend.generation.answer.run_response"

QUERY = "What is the MAB for an SBI savings account?"
SEARCH = "SBI savings account monthly average balance requirement"


def context(score: float | None, text: str = "Monthly average balance of Rs 3000 applies.") -> dict:
    source = {"institution": "SBI", "document_name": "sbi_charges.pdf", "page": 0,
              "parent_text": text, "child_text": text, "rerank_score": score}
    return {"formatted_context": f"[Source 1] {text}", "sources": [source], "detected_institutions": ["SBI"]}


ANSWER = {
    "answer": "SBI requires a monthly average balance of Rs 3000.",
    "citations": [{"bank": "SBI", "institution": "SBI", "document_name": "sbi_charges.pdf",
                   "clause_text": "Monthly average balance of Rs 3000 applies.", "page": 1}],
    "disclaimer": "This is based on the quoted pages only and may not be the full or latest rule. Confirm with your bank before acting.",
    "model": "test-model",
    "no_results": False,
}


def llm(*replies: dict | Exception) -> list:
    """Scripted LLM replies, in call order (dicts are sent as JSON text)."""
    return [r if isinstance(r, Exception) else json.dumps(r) for r in replies]


def proceed(search_query: str = SEARCH) -> dict:
    return {"in_scope": True, "needs_clarification": False, "clarifying_question": None,
            "search_query": search_query}


SUPPORTED = {"supported": True, "unsupported_claims": []}


def run(query: str = QUERY, query_type: str = "query_only") -> dict:
    return graph.run_agent(query, collection_name="bank_knowledge", document_name=None, query_type=query_type)


def nodes(result: dict) -> list[str]:
    return [step["node"] for step in result["agent_trace"]]


@needs_langgraph
class AgentGraphTests(unittest.TestCase):
    def test_out_of_scope_question_is_refused_before_retrieval(self):
        reply = {"in_scope": False, "needs_clarification": False, "clarifying_question": None,
                 "search_query": "IPL winner"}
        with patch(LLM, side_effect=llm(reply)), patch(RETRIEVAL) as retrieval, patch(RESPONSE) as response:
            result = run("Who won the IPL in 2023?")

        retrieval.assert_not_called()
        response.assert_not_called()
        self.assertEqual(result["answer"], graph.OUT_OF_SCOPE_ANSWER)
        self.assertTrue(result["no_results"])
        self.assertEqual(result["citations"], [])
        self.assertEqual(nodes(result), ["analyse_query"])
        self.assertEqual(result["llm_calls"], 1)

    def test_ambiguous_question_returns_clarifying_question(self):
        reply = {"in_scope": True, "needs_clarification": True,
                 "clarifying_question": "Which product's charges: savings account, debit card or loan?",
                 "search_query": "charges"}
        with patch(LLM, side_effect=llm(reply)), patch(RETRIEVAL) as retrieval:
            result = run("What are the charges?")

        retrieval.assert_not_called()
        self.assertTrue(result["needs_clarification"])
        self.assertEqual(result["clarifying_question"], reply["clarifying_question"])
        self.assertEqual(result["answer"], reply["clarifying_question"])
        self.assertEqual(result["citations"], [])

    def test_uploaded_document_questions_are_never_sent_back_for_clarification(self):
        reply = {"in_scope": True, "needs_clarification": True, "clarifying_question": "Which charges?",
                 "search_query": "charges in this document"}
        with patch(LLM, side_effect=llm(reply, SUPPORTED)), \
                patch(RETRIEVAL, return_value=context(0.9)) as retrieval, patch(RESPONSE, return_value=ANSWER):
            result = run("What are the charges?", query_type="query_with_document")

        retrieval.assert_called_once()
        self.assertFalse(result["needs_clarification"])

    def test_normal_path_retrieves_once_and_answers_the_original_question(self):
        with patch(LLM, side_effect=llm(proceed(), SUPPORTED)), \
                patch(RETRIEVAL, return_value=context(0.9)) as retrieval, \
                patch(RESPONSE, return_value=ANSWER) as response:
            result = run()

        retrieval.assert_called_once_with(SEARCH, collection_name="bank_knowledge", document_name=None)
        self.assertEqual(response.call_args.kwargs["query"], QUERY)  # original, not the rewrite
        self.assertEqual(nodes(result), ["analyse_query", "retrieve", "grade_evidence", "generate", "verify_answer"])
        self.assertEqual(result["answer"], ANSWER["answer"])
        self.assertEqual(result["citations"], ANSWER["citations"])
        self.assertFalse(result["needs_clarification"])
        self.assertEqual(result["llm_calls"], 3)  # analyse + generate + verify
        for step in result["agent_trace"]:
            self.assertIsInstance(step["duration_ms"], float)

    def test_weak_evidence_triggers_exactly_one_rewrite_and_retry(self):
        rewrite = {"search_query": "SBI savings account non-maintenance of average balance charges"}
        strong = context(0.8)
        with patch(LLM, side_effect=llm(proceed(), rewrite, SUPPORTED)), \
                patch(RETRIEVAL, side_effect=[context(0.05), strong]) as retrieval, \
                patch(RESPONSE, return_value=ANSWER) as response:
            result = run()

        self.assertEqual(retrieval.call_count, 2)
        self.assertEqual(retrieval.call_args_list[1].args[0], rewrite["search_query"])
        self.assertEqual(response.call_args.kwargs["context"], strong)  # latest evidence is used
        self.assertEqual(nodes(result).count("rewrite_query"), 1)
        self.assertEqual(result["llm_calls"], 4)

    def test_still_weak_after_retry_generates_anyway(self):
        rewrite = {"search_query": "SBI savings account non-maintenance charges"}
        not_found = {**ANSWER, "answer": "Not found.", "citations": [], "no_results": True}
        with patch(LLM, side_effect=llm(proceed(), rewrite)), \
                patch(RETRIEVAL, side_effect=[context(0.05), context(0.04)]) as retrieval, \
                patch(RESPONSE, return_value=not_found) as response:
            result = run()

        self.assertEqual(retrieval.call_count, 2)  # never a second retry
        response.assert_called_once()
        self.assertTrue(result["no_results"])
        self.assertEqual(result["agent_trace"][-1]["decision"], "skipped")  # refusals are not verified

    def test_failed_rewrite_skips_the_retry(self):
        with patch(LLM, side_effect=llm(proceed(), RuntimeError("LLM down"), SUPPORTED)), \
                patch(RETRIEVAL, return_value=context(0.05)) as retrieval, patch(RESPONSE, return_value=ANSWER):
            result = run()

        retrieval.assert_called_once()  # same query again would find the same evidence
        self.assertEqual(nodes(result)[-3:], ["rewrite_query", "generate", "verify_answer"])

    def test_unsupported_main_claim_becomes_a_refusal(self):
        verdict = {"supported": False, "unsupported_claims": ["Rs 3000 minimum balance"]}
        with patch(LLM, side_effect=llm(proceed(), verdict)), \
                patch(RETRIEVAL, return_value=context(0.9)), patch(RESPONSE, return_value=ANSWER):
            result = run()

        self.assertEqual(result["answer"], graph.NOT_VERIFIED_ANSWER)
        self.assertEqual(result["citations"], [])
        self.assertTrue(result["no_results"])

    def test_unsupported_minor_claim_keeps_answer_with_warning(self):
        verdict = {"supported": True, "unsupported_claims": ["waived for salary accounts"]}
        with patch(LLM, side_effect=llm(proceed(), verdict)), \
                patch(RETRIEVAL, return_value=context(0.9)), patch(RESPONSE, return_value=ANSWER):
            result = run()

        self.assertEqual(result["answer"], ANSWER["answer"])
        self.assertEqual(result["citations"], ANSWER["citations"])
        self.assertFalse(result["no_results"])
        self.assertIn("waived for salary accounts", result["warning"])
        self.assertTrue(result["warning"].startswith(
            "Part of this answer could not be matched to the quoted text. Please confirm these details with the bank:"))

    def test_long_flagged_claims_are_cut_to_200_characters(self):
        warning = graph._partly_verified_warning(["x" * 150, "y" * 150])
        details = warning[len(graph.PARTLY_VERIFIED_WARNING) + 1:]
        self.assertEqual(len(details), 200)
        self.assertTrue(details.endswith("..."))

    def test_analyse_failure_falls_back_to_the_original_query(self):
        with patch(LLM, side_effect=llm(RuntimeError("LLM down"), SUPPORTED)), \
                patch(RETRIEVAL, return_value=context(0.9)) as retrieval, patch(RESPONSE, return_value=ANSWER):
            result = run()

        self.assertEqual(retrieval.call_args.args[0], QUERY)
        self.assertEqual(result["answer"], ANSWER["answer"])
        self.assertTrue(result["agent_trace"][0]["decision"].startswith("fallback"))


class AgentNodeTests(unittest.TestCase):
    """Single nodes, called directly (no LangGraph needed)."""

    def test_invalid_json_from_analyse_falls_back_to_original_query(self):
        with patch(LLM, return_value="not json"):
            update = graph.analyse_query({"query": QUERY, "query_type": "query_only"})
        self.assertEqual(update["search_query"], QUERY)
        self.assertNotIn("response", update)

    def test_rewrite_that_drops_a_bank_name_is_ignored(self):
        self.assertEqual(graph._safe_search_query(QUERY, "savings account minimum balance"), QUERY)
        self.assertEqual(graph._safe_search_query(QUERY, SEARCH), SEARCH)
        self.assertEqual(graph._safe_search_query(QUERY, "  "), QUERY)

    def test_rewrite_that_adds_a_bank_name_is_ignored(self):
        self.assertEqual(graph._safe_search_query(QUERY, SEARCH + " HDFC"), QUERY)
        self.assertEqual(graph._safe_search_query("savings account charges", "SBI savings account charges"),
                         "savings account charges")

    def test_trace_and_info_logs_never_contain_the_query_text(self):
        with patch(LLM, return_value=json.dumps(proceed())), \
                self.assertLogs("backend.agent.graph", level="INFO") as logs:
            update = graph.analyse_query({"query": QUERY, "query_type": "query_only"})
        self.assertEqual(update["trace"][0]["decision"], "proceed: rewritten query")
        self.assertEqual(set(update["trace"][0]), {"node", "decision", "duration_ms"})
        for line in logs.output:
            self.assertNotIn("monthly average balance", line)
            self.assertNotIn("MAB", line)

    def test_grading_uses_rerank_score_threshold(self):
        with patch.object(settings, "AGENT_WEAK_EVIDENCE_SCORE", 0.2):
            weak = graph.grade_evidence({"context": context(0.1), "search_query": SEARCH})
            strong = graph.grade_evidence({"context": context(0.3), "search_query": SEARCH})
        self.assertFalse(weak["evidence_ok"])
        self.assertTrue(strong["evidence_ok"])

    def test_grading_without_rerank_scores_uses_word_overlap(self):
        unrelated = context(None, text="Locker rent is payable annually in advance.")
        self.assertTrue(graph.grade_evidence({"context": context(None), "search_query": SEARCH})["evidence_ok"])
        self.assertFalse(graph.grade_evidence({"context": unrelated, "search_query": SEARCH})["evidence_ok"])
        self.assertFalse(graph.grade_evidence({"context": {"sources": []}, "search_query": SEARCH})["evidence_ok"])

    def test_numbers_match_regardless_of_currency_sign_and_commas(self):
        self.assertEqual(graph.missing_numbers("The fee is ₹1,000.", ["A charge of Rs. 1000 applies."]), [])
        self.assertEqual(graph.missing_numbers("Rate: 7.60% p.a.", ["interest of 7.60 % per annum"]), [])
        self.assertEqual(graph.missing_numbers("Rate: 7.6%", ["interest of 7.60%"]), [])
        self.assertEqual(graph.missing_numbers("Report within 30 days.", ["within 30 days of the transaction"]), [])

    def test_numbers_missing_from_the_cited_clauses_are_reported(self):
        self.assertEqual(graph.missing_numbers("The fee is ₹10,000.", ["A charge of Rs. 1000 applies."]), ["10000"])
        self.assertEqual(graph.missing_numbers("Rate: 7.65%", ["interest of 7.60%"]), ["7.65"])

    def test_numbers_from_the_question_and_retrieved_evidence_are_allowed(self):
        # Regression from eval question A07: the answer repeated the question's date and
        # added "first 5 free" from the same page; the old check refused a correct answer.
        answer = "From 1 February 2025, SBI charges Rs 21 + GST after the first 5 free transactions."
        clause = ["Charges for Financial transactions (cash withdrawal) beyond the free limits: Rs 21 + GST"]
        question = "From 1 February 2025, what does SBI charge at another bank's ATM beyond the free limit?"
        evidence = ["Savings accounts get 5 free transactions a month at other bank ATMs."]
        self.assertEqual(graph.missing_numbers(answer, clause, question=question, evidence=evidence), [])
        # An invented figure is still caught.
        self.assertEqual(graph.missing_numbers("Rs 25 + GST", clause, question=question, evidence=evidence), ["25"])
        self.assertEqual(graph.missing_numbers("Report within 3 days.", ["within 30 days"]), ["3"])
        self.assertEqual(graph.missing_numbers("No numbers here.", []), [])

    def test_unsupported_number_is_refused_without_an_llm_call(self):
        wrong = {**ANSWER, "answer": "SBI requires a monthly average balance of Rs 5000."}
        state = {"query": QUERY, "response": wrong, "context": context(0.9)}
        with patch(LLM) as llm_call:
            update = graph.verify_answer(state)
        llm_call.assert_not_called()
        self.assertEqual(update["response"]["answer"], graph.NOT_VERIFIED_ANSWER)
        self.assertTrue(update["response"]["no_results"])
        self.assertIn("['5000']", update["trace"][0]["decision"])
        self.assertNotIn("llm_calls", update)

    def test_llm_verifier_can_be_switched_off(self):
        state = {"query": QUERY, "response": ANSWER, "context": context(0.9)}
        with patch.object(settings, "AGENT_LLM_VERIFY", False), patch(LLM) as llm_call:
            update = graph.verify_answer(state)
        llm_call.assert_not_called()
        self.assertNotIn("response", update)  # answer kept
        self.assertIn("LLM verifier off", update["trace"][0]["decision"])

    def test_verifier_failure_keeps_the_cited_answer(self):
        state = {"query": QUERY, "response": ANSWER, "context": context(0.9)}
        with patch(LLM, side_effect=RuntimeError("LLM down")):
            update = graph.verify_answer(state)
        self.assertNotIn("response", update)  # unchanged
        self.assertIn("verifier unavailable", update["trace"][0]["decision"])


class ChatAgentModeTests(unittest.TestCase):
    def test_chat_uses_the_agent_when_agent_mode_is_on(self):
        from backend.main import app

        agent_result = {**ANSWER, "needs_clarification": False, "clarifying_question": None, "llm_calls": 3,
                        "agent_trace": [{"node": "retrieve", "decision": "1 sources", "duration_ms": 5.0},
                                        {"node": "generate", "decision": "answer", "duration_ms": 7.0}]}
        with patch.object(settings, "AGENT_MODE", True), \
                patch("backend.api.chat.localize_answer", side_effect=lambda answer, _language: answer), \
                patch("backend.agent.run_agent", return_value=agent_result) as agent, \
                patch(RETRIEVAL) as retrieval, patch(RESPONSE) as response:
            reply = TestClient(app).post("/api/chat/query", json={"query": QUERY})

        self.assertEqual(reply.status_code, 200)
        agent.assert_called_once()
        retrieval.assert_not_called()
        response.assert_not_called()
        body = reply.json()
        self.assertEqual(body["answer"], ANSWER["answer"])
        self.assertEqual(body["agent_trace"], agent_result["agent_trace"])
        self.assertFalse(body["needs_clarification"])
        self.assertEqual(body["timings_ms"]["retrieval"], 5.0)
        self.assertEqual(body["timings_ms"]["generation"], 7.0)
        self.assertIn("agent", body["timings_ms"])


if __name__ == "__main__":
    unittest.main()

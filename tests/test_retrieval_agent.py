"""Offline checks that run_retrieval applies the institution filtering policy."""

import unittest
from unittest.mock import patch

from backend.agents.retrieval_agent import institutions_to_search, run_retrieval


def _fake_hit(institution: str) -> dict:
    text = f"{institution} requires a minimum balance of Rs. 1,000 in savings accounts."
    return {
        "score": 0.9,
        "payload": {
            "institution": institution,
            "source_type": "bank",
            "document_name": f"{institution.lower()}_fees.pdf",
            "page": 1,
            "parent_id": f"{institution}-p1",
            "child_id": f"{institution}-c1",
            "parent_text": text,
            "child_text": text,
        },
    }


def _institution_condition(query_filter):
    if query_filter is None:
        return None
    for condition in query_filter.must:
        if condition.key == "institution":
            return condition.match.any
    return None


def _condition_keys(query_filter) -> list[str]:
    return [condition.key for condition in query_filter.must] if query_filter else []


@patch("backend.rag.parent_child_retriever.rerank_results", side_effect=lambda q, results, top_n: results[:top_n])
@patch("backend.rag.parent_child_retriever.embed_query", return_value=[0.1, 0.2])
class RunRetrievalFilterTests(unittest.TestCase):
    def _run(self, query: str, search_side_effect=None, **kwargs):
        side_effect = search_side_effect or [[_fake_hit("SBI")]]
        with patch("backend.rag.parent_child_retriever.search_vectors", side_effect=side_effect) as search:
            context = run_retrieval(query, top_k=5, top_n=3, **kwargs)
        return context, search

    def test_single_bank_filters_to_that_bank_and_rbi(self, _embed, _rerank):
        context, search = self._run("What is the minimum balance for an SBI savings account?")
        query_filter = search.call_args.kwargs["query_filter"]
        self.assertEqual(_institution_condition(query_filter), ["SBI", "RBI"])
        self.assertEqual(context["detected_institutions"], ["SBI"])
        self.assertFalse(context["institution_filter_fallback"])
        self.assertEqual(context["sources"][0]["institution"], "SBI")

    def test_two_banks_filter_to_both_and_rbi(self, _embed, _rerank):
        _, search = self._run("Compare HDFC and ICICI savings accounts")
        self.assertEqual(_institution_condition(search.call_args.kwargs["query_filter"]), ["HDFC", "ICICI", "RBI"])

    def test_only_rbi(self, _embed, _rerank):
        _, search = self._run("What are the RBI KYC rules?")
        self.assertEqual(_institution_condition(search.call_args.kwargs["query_filter"]), ["RBI"])

    def test_no_bank_means_no_filter(self, _embed, _rerank):
        context, search = self._run("What documents do I need to open a savings account?")
        self.assertIsNone(search.call_args.kwargs["query_filter"])
        self.assertEqual(context["detected_institutions"], [])

    def test_uploaded_document_query_keeps_only_document_name(self, _embed, _rerank):
        context, search = self._run(
            "What does this SBI letter say about charges?",
            collection_name="uploaded_documents",
            filters={"document_name": "letter.pdf"},
        )
        query_filter = search.call_args.kwargs["query_filter"]
        self.assertEqual(_condition_keys(query_filter), ["document_name"])
        self.assertEqual(search.call_args.kwargs["collection_name"], "uploaded_documents")
        self.assertEqual(context["detected_institutions"], ["SBI"])

    def test_caller_filter_is_combined_with_institutions(self, _embed, _rerank):
        _, search = self._run("SBI savings rules", filters={"source_type": "bank"})
        query_filter = search.call_args.kwargs["query_filter"]
        self.assertEqual(sorted(_condition_keys(query_filter)), ["institution", "source_type"])

    def test_empty_filtered_result_falls_back_to_unfiltered(self, _embed, _rerank):
        context, search = self._run(
            "Kotak minimum balance", search_side_effect=[[], [_fake_hit("HDFC")]],
        )
        self.assertEqual(search.call_count, 2)
        self.assertEqual(_institution_condition(search.call_args_list[0].kwargs["query_filter"]), ["KOTAK", "RBI"])
        self.assertIsNone(search.call_args_list[1].kwargs["query_filter"])
        self.assertTrue(context["institution_filter_fallback"])
        self.assertEqual(len(context["sources"]), 1)


class InstitutionsToSearchTests(unittest.TestCase):
    def test_policy(self):
        self.assertEqual(institutions_to_search([]), [])
        self.assertEqual(institutions_to_search(["RBI"]), ["RBI"])
        self.assertEqual(institutions_to_search(["SBI"]), ["SBI", "RBI"])
        self.assertEqual(institutions_to_search(["RBI", "SBI"]), ["RBI", "SBI"])


if __name__ == "__main__":
    unittest.main()

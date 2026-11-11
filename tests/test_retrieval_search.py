"""Offline checks for retrieval scoping, filters and the empty-result fallback.

The embedder, Qdrant search and reranker are mocked: no model, no database.
"""

import unittest
from unittest.mock import patch

from qdrant_client.models import MatchAny, MatchValue

from backend.retrieval.filters import build_filter
from backend.retrieval.search import institutions_to_search, run_retrieval, search_chunks

SEARCH = "backend.retrieval.search.search_vectors"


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


def _conditions(query_filter) -> dict:
    return {condition.key: condition.match for condition in query_filter.must} if query_filter else {}


def _institutions(query_filter):
    match = _conditions(query_filter).get("institution")
    return match.any if match else None


class FilterTests(unittest.TestCase):
    def test_institutions_and_document_name_are_both_kept(self):
        conditions = _conditions(build_filter(institutions=["SBI", "RBI"], document_name="fees.pdf"))
        self.assertIsInstance(conditions["institution"], MatchAny)
        self.assertEqual(conditions["institution"].any, ["SBI", "RBI"])
        self.assertEqual(conditions["document_name"], MatchValue(value="fees.pdf"))

    def test_no_conditions_means_no_filter(self):
        self.assertIsNone(build_filter())
        self.assertIsNone(build_filter(institutions=[]))


@patch("backend.retrieval.search.rerank_results", side_effect=lambda q, results, top_n: results[:top_n])
@patch("backend.retrieval.search.embed_query", return_value=[0.1, 0.2])
class RunRetrievalTests(unittest.TestCase):
    def _run(self, query: str, search_side_effect=None, **kwargs):
        side_effect = search_side_effect or [[_fake_hit("SBI")]]
        with patch(SEARCH, side_effect=side_effect) as search:
            context = run_retrieval(query, top_k=5, top_n=3, **kwargs)
        return context, search

    def test_single_bank_filters_to_that_bank_and_rbi(self, _embed, _rerank):
        context, search = self._run("What is the minimum balance for an SBI savings account?")
        self.assertEqual(_institutions(search.call_args.kwargs["query_filter"]), ["SBI", "RBI"])
        self.assertEqual(context["detected_institutions"], ["SBI"])
        self.assertFalse(context["institution_filter_fallback"])
        self.assertEqual(context["sources"][0]["institution"], "SBI")
        self.assertIn("SOURCE 1", context["formatted_context"])

    def test_two_banks_filter_to_both_and_rbi(self, _embed, _rerank):
        _, search = self._run("Compare HDFC and ICICI savings accounts")
        self.assertEqual(_institutions(search.call_args.kwargs["query_filter"]), ["HDFC", "ICICI", "RBI"])

    def test_only_rbi(self, _embed, _rerank):
        _, search = self._run("What are the RBI KYC rules?")
        self.assertEqual(_institutions(search.call_args.kwargs["query_filter"]), ["RBI"])

    def test_no_bank_means_no_filter(self, _embed, _rerank):
        context, search = self._run("What documents do I need to open a savings account?")
        self.assertIsNone(search.call_args.kwargs["query_filter"])
        self.assertEqual(context["detected_institutions"], [])

    def test_uploaded_document_query_filters_only_on_document_name(self, _embed, _rerank):
        context, search = self._run(
            "What does this SBI letter say about charges?",
            collection_name="uploaded_documents",
            document_name="letter.pdf",
        )
        self.assertEqual(list(_conditions(search.call_args.kwargs["query_filter"])), ["document_name"])
        self.assertEqual(search.call_args.kwargs["collection_name"], "uploaded_documents")
        self.assertEqual(context["detected_institutions"], ["SBI"])

    def test_empty_filtered_result_falls_back_to_unfiltered(self, _embed, _rerank):
        context, search = self._run("Kotak minimum balance", search_side_effect=[[], [_fake_hit("HDFC")]])
        self.assertEqual(search.call_count, 2)
        self.assertEqual(_institutions(search.call_args_list[0].kwargs["query_filter"]), ["KOTAK", "RBI"])
        self.assertIsNone(search.call_args_list[1].kwargs["query_filter"])
        self.assertTrue(context["institution_filter_fallback"])
        self.assertEqual(len(context["sources"]), 1)

    def test_hits_missing_required_fields_are_dropped(self, _embed, _rerank):
        broken = _fake_hit("SBI")
        broken["payload"]["parent_text"] = ""
        context, _ = self._run("SBI fees", search_side_effect=[[broken, _fake_hit("RBI")]])
        self.assertEqual([s["institution"] for s in context["sources"]], ["RBI"])


@patch("backend.retrieval.search.rerank_results", side_effect=lambda q, results, top_n: results[:top_n])
@patch("backend.retrieval.search.embed_query", return_value=[0.1, 0.2])
class SearchChunksFallbackTests(unittest.TestCase):
    def test_fallback_keeps_document_name_condition(self, _embed, _rerank):
        with patch(SEARCH, side_effect=[[], []]) as search:
            search_chunks("fees", "c", 5, 3, institutions=["SBI"], document_name="fees.pdf",
                          fallback_without_institution=True)
        self.assertEqual(list(_conditions(search.call_args_list[1].kwargs["query_filter"])), ["document_name"])

    def test_no_retry_when_fallback_not_requested(self, _embed, _rerank):
        with patch(SEARCH, return_value=[]) as search:
            hits, used_fallback = search_chunks("fees", "c", 5, 3, institutions=["SBI"])
        self.assertEqual(search.call_count, 1)
        self.assertFalse(used_fallback)
        self.assertEqual(hits, [])

    def test_no_retry_when_filtered_search_has_results(self, _embed, _rerank):
        with patch(SEARCH, return_value=[_fake_hit("SBI")]) as search:
            hits, used_fallback = search_chunks("fees", "c", 5, 3, institutions=["SBI", "RBI"],
                                                fallback_without_institution=True)
        self.assertEqual(search.call_count, 1)
        self.assertFalse(used_fallback)
        self.assertEqual(len(hits), 1)

    def test_empty_query_is_rejected(self, _embed, _rerank):
        with self.assertRaises(ValueError):
            search_chunks("   ", "c", 5, 3)


class InstitutionsToSearchTests(unittest.TestCase):
    def test_policy(self):
        self.assertEqual(institutions_to_search([]), [])
        self.assertEqual(institutions_to_search(["RBI"]), ["RBI"])
        self.assertEqual(institutions_to_search(["SBI"]), ["SBI", "RBI"])
        self.assertEqual(institutions_to_search(["RBI", "SBI"]), ["RBI", "SBI"])


if __name__ == "__main__":
    unittest.main()

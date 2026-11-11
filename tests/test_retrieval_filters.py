"""Offline checks for metadata filter construction and the empty-result fallback."""

import unittest
from unittest.mock import patch

from qdrant_client.models import MatchAny, MatchValue

from backend.rag.metadata_filter import build_filter, build_multi_institution_filter
from backend.rag.parent_child_retriever import retrieve_with_parent_context


def _conditions_by_key(query_filter) -> dict:
    return {condition.key: condition.match for condition in query_filter.must}


def _fake_hit(institution: str = "RBI") -> dict:
    text = "Customers have zero liability for third-party fraud reported within three days."
    return {
        "score": 0.8,
        "payload": {
            "institution": institution,
            "source_type": "regulator",
            "document_name": "liability.pdf",
            "page": 2,
            "parent_id": f"{institution}-p1",
            "child_id": f"{institution}-c1",
            "parent_text": text,
            "child_text": text,
        },
    }


class FilterConstructionTests(unittest.TestCase):
    def test_institutions_and_document_name_are_both_kept(self):
        query_filter = build_filter(institutions=["SBI", "RBI"], document_name="fees.pdf")
        conditions = _conditions_by_key(query_filter)
        self.assertIsInstance(conditions["institution"], MatchAny)
        self.assertEqual(conditions["institution"].any, ["SBI", "RBI"])
        self.assertEqual(conditions["document_name"], MatchValue(value="fees.pdf"))
        self.assertFalse(query_filter.should)

    def test_multi_institution_filter_keeps_other_conditions(self):
        query_filter = build_multi_institution_filter(["SBI", "HDFC"], source_type="bank")
        conditions = _conditions_by_key(query_filter)
        self.assertEqual(conditions["institution"].any, ["SBI", "HDFC"])
        self.assertEqual(conditions["source_type"], MatchValue(value="bank"))

    def test_no_arguments_means_no_filter(self):
        self.assertIsNone(build_filter())
        self.assertIsNone(build_filter(institutions=[]))


@patch("backend.rag.parent_child_retriever.rerank_results", side_effect=lambda q, results, top_n: results[:top_n])
@patch("backend.rag.parent_child_retriever.embed_query", return_value=[0.1, 0.2])
class FallbackTests(unittest.TestCase):
    def test_empty_filtered_search_retries_without_institution(self, _embed, _rerank):
        with patch(
            "backend.rag.parent_child_retriever.search_vectors",
            side_effect=[[], [_fake_hit()]],
        ) as search:
            result = retrieve_with_parent_context(
                "zero liability rules",
                top_k=5,
                top_n=3,
                institutions=["KOTAK", "RBI"],
                fallback_without_institution=True,
            )
        self.assertEqual(search.call_count, 2)
        first_filter = search.call_args_list[0].kwargs["query_filter"]
        self.assertEqual(_conditions_by_key(first_filter)["institution"].any, ["KOTAK", "RBI"])
        self.assertIsNone(search.call_args_list[1].kwargs["query_filter"])
        self.assertTrue(result["institution_filter_fallback"])
        self.assertEqual(len(result["results"]), 1)

    def test_fallback_keeps_document_name_condition(self, _embed, _rerank):
        with patch("backend.rag.parent_child_retriever.search_vectors", side_effect=[[], []]) as search:
            retrieve_with_parent_context(
                "fees", institution="SBI", document_name="fees.pdf", fallback_without_institution=True,
            )
        retry_filter = search.call_args_list[1].kwargs["query_filter"]
        self.assertEqual(list(_conditions_by_key(retry_filter)), ["document_name"])

    def test_no_retry_when_fallback_not_requested(self, _embed, _rerank):
        with patch("backend.rag.parent_child_retriever.search_vectors", return_value=[]) as search:
            result = retrieve_with_parent_context("fees", institution="SBI")
        self.assertEqual(search.call_count, 1)
        self.assertFalse(result["institution_filter_fallback"])
        self.assertEqual(result["results"], [])

    def test_no_retry_when_filtered_search_has_results(self, _embed, _rerank):
        with patch("backend.rag.parent_child_retriever.search_vectors", return_value=[_fake_hit("SBI")]) as search:
            result = retrieve_with_parent_context(
                "fees", institutions=["SBI", "RBI"], fallback_without_institution=True,
            )
        self.assertEqual(search.call_count, 1)
        self.assertFalse(result["institution_filter_fallback"])


if __name__ == "__main__":
    unittest.main()

"""Offline checks for reranking order and citation source validation."""

import unittest
from unittest.mock import patch

from backend.generation.answer import _is_no_evidence_answer, _verified_citations
from backend.retrieval.reranker import rerank_results


class _FakeCrossEncoder:
    def predict(self, pairs, batch_size=None, show_progress_bar=False):
        self.pairs = pairs
        return [0.2, 0.9, 0.4]


class RerankingAndCitationTests(unittest.TestCase):
    def test_reranker_orders_cross_encoder_scores_and_keeps_top_n(self):
        model = _FakeCrossEncoder()
        results = [
            {"payload": {"child_text": "first"}, "score": 0.99},
            {"payload": {"child_text": "second"}, "score": 0.80},
            {"payload": {"child_text": "third"}, "score": 0.70},
        ]
        with patch("backend.retrieval.reranker.get_reranker_model", return_value=model):
            selected = rerank_results("query", results, top_n=2)
        self.assertEqual([item["payload"]["child_text"] for item in selected], ["second", "third"])
        self.assertEqual([item["rerank_score"] for item in selected], [0.9, 0.4])
        self.assertEqual(model.pairs[1], ("query", "second"))

    def test_only_retrieved_clause_citations_are_exposed(self):
        # Sources store 0-based pages; the LLM cites the 1-based page it was shown.
        sources = [{
            "institution": "SBI", "document_name": "fees.pdf", "page": 3,
            "parent_text": "SBI requires a minimum balance of Rs. 1,000 in this account.",
        }]
        citations = _verified_citations([
            {"bank": "SBI", "document_name": "fees.pdf", "page": 4, "clause_text": "requires a minimum balance of Rs. 1,000"},
            {"bank": "Other Bank", "document_name": "fees.pdf", "page": 4, "clause_text": "made up"},
        ], sources)
        self.assertEqual(len(citations), 1)
        self.assertEqual(citations[0]["bank"], "SBI")
        self.assertEqual(citations[0]["page"], 4)

    def test_no_evidence_response_can_be_uncited_without_allowing_factual_claims(self):
        self.assertTrue(_is_no_evidence_answer("The context does not provide the minimum balance."))
        self.assertFalse(_is_no_evidence_answer("SBI requires a minimum balance of Rs. 1,000."))


if __name__ == "__main__":
    unittest.main()

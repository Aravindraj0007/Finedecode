"""Citation pages through the real chain: build_context -> build_prompt -> run_response.

Only generate_response (the LLM call) is mocked. The parent block runs across
0-based pages 2-3 (PDF pages 3-4); each child knows its own page.
"""

import json
import unittest
from unittest.mock import patch

from backend.generation import llm_client
from backend.generation.answer import UNVERIFIED_ANSWER, run_response
from backend.generation.prompts import build_prompt
from backend.retrieval.context import build_context

CLAUSE_A = "Cash withdrawal at other bank ATMs is free for 3 transactions."
CLAUSE_B = "Thereafter a charge of Rs. 21 per transaction applies."
PARENT = f"ATM charges. {CLAUSE_A} Some filler text about limits. {CLAUSE_B}"
DOC = "280223-ATM Service Charges.pdf"


def _hit(child_text: str, page: int, page_end: int | None = None, **extra) -> dict:
    hit = {
        "score": 0.9, "rerank_score": 0.8, "institution": "SBI", "document_name": DOC,
        "page": page, "page_end": page if page_end is None else page_end,
        "parent_page": 2, "parent_page_end": 3, "effective_date": "2023-04-01",
        "parent_id": "SBI_x_P0001", "child_id": f"SBI_x_P0001_C{page}",
        "parent_text": PARENT, "child_text": child_text,
    }
    hit.update(extra)
    return hit


def _answer(clause: str, page: int) -> str:
    return json.dumps({"answer_found": True, "answer": "SBI charges Rs. 21 after 3 free transactions.",
                       "citations": [{"bank": "SBI", "document_name": DOC, "clause_text": clause, "page": page}]})


class CitationPageChainTests(unittest.TestCase):
    def setUp(self):
        self.context = build_context("ATM charges?", [_hit(CLAUSE_A, 2), _hit(CLAUSE_B, 3)])

    def _run(self, raw: str) -> dict:
        with patch.object(llm_client, "generate_response", return_value=raw):
            return run_response("ATM charges?", self.context)

    def test_prompt_shows_the_parent_page_span(self):
        user = build_prompt("ATM charges?", self.context)[1]["content"]
        self.assertIn("Pages: 3–4", user)
        self.assertEqual(user.count(PARENT), 1)

    def test_clause_on_second_page_gets_that_page_even_if_first_page_is_cited(self):
        result = self._run(_answer(CLAUSE_B, 3))
        self.assertFalse(result["no_results"])
        self.assertEqual(result["citations"][0]["page"], 4)

    def test_citing_the_later_page_of_the_span_is_accepted(self):
        result = self._run(_answer(CLAUSE_B, 4))
        self.assertEqual(result["citations"][0]["page"], 4)
        result = self._run(_answer(CLAUSE_A, 4))
        self.assertEqual(result["citations"][0]["page"], 3)

    def test_citation_carries_contract_fields(self):
        citation = self._run(_answer(CLAUSE_A, 3))["citations"][0]
        self.assertEqual(citation["display_title"], "ATM Service Charges")
        self.assertEqual(citation["effective_date"], "2023-04-01")
        self.assertFalse(citation["is_upload"])
        self.assertEqual(set(citation), {"bank", "institution", "document_name", "display_title",
                                         "clause_text", "page", "effective_date", "is_upload"})

    def test_page_outside_the_span_is_rejected(self):
        result = self._run(_answer(CLAUSE_B, 5))
        self.assertEqual(result["answer"], UNVERIFIED_ANSWER)
        self.assertEqual(result["citations"], [])

    def test_clause_spanning_two_children_keeps_the_cited_page(self):
        straddling = "filler text about limits. Thereafter a charge"
        result = self._run(_answer(straddling, 4))
        self.assertEqual(result["citations"][0]["page"], 4)

    def test_points_without_parent_span_fall_back_to_the_child_page(self):
        old = {k: v for k, v in _hit(CLAUSE_A, 2).items() if k not in ("parent_page", "parent_page_end")}
        self.context = build_context("ATM charges?", [old])
        self.assertIn("Page: 3\n", self.context["formatted_context"])
        self.assertEqual(self._run(_answer(CLAUSE_A, 3))["citations"][0]["page"], 3)


if __name__ == "__main__":
    unittest.main()

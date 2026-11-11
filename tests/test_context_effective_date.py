"""The context block shows a document's effective date when it is known."""

import unittest

from backend.rag.context_builder import build_context


def _child(parent_id: str, **extra) -> dict:
    return {
        "rank": 1, "score": 0.9, "institution": "SBI", "document_name": "fees.pdf",
        "page": 0, "parent_id": parent_id, "child_id": f"{parent_id}-c1",
        "parent_text": "Minimum balance Rs. 1,000.", "child_text": "Minimum balance",
        "parent_child_valid": True, **extra,
    }


class EffectiveDateInContextTests(unittest.TestCase):
    def test_effective_date_line_is_added_when_present(self):
        ctx = build_context("q", {"child_results": [_child("p1", effective_date="2023-04-01")]})
        self.assertIn("Page: 1\nEffective date: 2023-04-01\nText:", ctx["formatted_context"])
        self.assertEqual(ctx["sources"][0]["effective_date"], "2023-04-01")

    def test_no_line_when_date_is_unknown(self):
        for extra in ({}, {"effective_date": None}):
            ctx = build_context("q", {"child_results": [_child("p1", **extra)]})
            self.assertNotIn("Effective date", ctx["formatted_context"])


if __name__ == "__main__":
    unittest.main()

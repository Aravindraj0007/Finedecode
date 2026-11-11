"""Offline checks for the rule-based request classifier."""

import unittest
from types import SimpleNamespace

from backend.routing.request_classifier import QUERY_ONLY, QUERY_WITH_DOCUMENT, classify_request


class ClassifyRequestTests(unittest.TestCase):
    def test_query_only_routes_to_bank_knowledge(self):
        routing = classify_request(query="What are SBI savings rates?")
        self.assertEqual(routing["request_type"], QUERY_ONLY)
        self.assertEqual(routing["collection"], "bank_knowledge")

    def test_document_name_routes_to_uploaded_documents(self):
        routing = classify_request(query="Any hidden fees?", document_name="letter.pdf")
        self.assertEqual(routing["request_type"], QUERY_WITH_DOCUMENT)
        self.assertEqual(routing["collection"], "uploaded_documents")
        self.assertEqual(routing["file_type"], ".pdf")

    def test_attached_file_still_routes_to_uploaded_documents(self):
        routing = classify_request(query="Summarize", file=SimpleNamespace(filename="a.PDF"))
        self.assertEqual(routing["request_type"], QUERY_WITH_DOCUMENT)
        self.assertEqual(routing["file_type"], ".pdf")

    def test_empty_request_is_rejected(self):
        with self.assertRaises(ValueError):
            classify_request(query="  ")


if __name__ == "__main__":
    unittest.main()

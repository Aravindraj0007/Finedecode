"""End to end: real ingestion payloads -> POST /api/chat/query -> cited answer.

Faked: the embedding model (embed_texts / embed_query), the Qdrant storage
(an in-memory QdrantClient), the cross-encoder and the LLM HTTP client.
Everything in between is the real code: chunking, payloads, bank filter,
search, context, prompt, JSON parsing, citation checks, the API response.
"""

import json
import unittest
from types import SimpleNamespace
from unittest.mock import patch

from fastapi.testclient import TestClient
from langchain_core.documents import Document
from qdrant_client import QdrantClient

from backend.generation import llm_client
from backend.ingestion import ingest_pipeline
from backend.main import app
from backend.retrieval import qdrant_store, reranker, search
from config import settings

SBI_DOC = "280223-ATM Service Charges.pdf"
CLAUSE = "A charge of Rs. 21 plus GST applies per transaction beyond the free limit."
# Page 1 (0-based 0) is filler, page 2 holds the clause; together they fit in
# one ~2000-character parent, so the parent spans PDF pages 1-2.
SBI_PAGES = [
    "SBI ATM service charges schedule for savings bank accounts. " * 18,
    CLAUSE + " Charges are revised from time to time.",
]
HDFC_DOC = "Consolidated-Savings-Account-Fees&Charges.pdf"
HDFC_PAGES = ["HDFC savings account fees: cheque book charges are listed in the annexure."]
QUESTION = "What does SBI charge for ATM transactions beyond the free limit?"


def _pages(institution: str, name: str, texts: list[str]) -> list[Document]:
    return [Document(page_content=text, metadata={
        "institution": institution, "source_type": "bank", "source": "official", "document_name": name,
        "document_type": "pdf", "category": "Service Charges", "page": number,
    }) for number, text in enumerate(texts)]


def _vector(text: str) -> list[float]:
    # Two-dimensional toy embedding: "ATM" text points one way, the rest the other.
    return [1.0, 0.1] if "ATM" in text else [0.1, 1.0]


class _FakeCrossEncoder:
    def predict(self, pairs, **_kwargs):
        return [0.9 if CLAUSE in text else 0.3 for _query, text in pairs]


class EndToEndChatTests(unittest.TestCase):
    def setUp(self):
        self.qdrant = QdrantClient(":memory:")
        self.prompts: list[list[dict]] = []
        patches = [
            patch.object(qdrant_store, "_client", self.qdrant),
            patch.object(ingest_pipeline, "get_vector_dimension", return_value=2),
            patch.object(ingest_pipeline, "embed_texts", side_effect=lambda texts: [_vector(t) for t in texts]),
            patch.object(search, "embed_query", side_effect=_vector),
            patch.object(reranker, "get_reranker_model", return_value=_FakeCrossEncoder()),
            patch.object(llm_client, "get_llm_client", return_value=self._fake_llm()),
            patch.object(settings, "AGENT_MODE", False),
        ]
        for patcher in patches:
            patcher.start()
            self.addCleanup(patcher.stop)
        for folder, name, texts in (("SBI", SBI_DOC, SBI_PAGES), ("HDFC", HDFC_DOC, HDFC_PAGES)):
            with patch.object(ingest_pipeline, "load_pdf", return_value=_pages(folder, name, texts)):
                result = ingest_pipeline.ingest_document(name, folder, settings.QDRANT_BANK_COLLECTION)
            self.assertEqual(result["status"], "success", result["message"])

    def _fake_llm(self):
        def create(**request):
            self.prompts.append(request["messages"])
            # The model cites the first page of the block it was shown ("Pages: 1–2").
            content = json.dumps({"answer_found": True,
                                  "answer": "SBI charges Rs. 21 plus GST per transaction beyond the free limit.",
                                  "citations": [{"bank": "SBI", "document_name": SBI_DOC,
                                                 "clause_text": CLAUSE, "page": 1}]})
            return SimpleNamespace(
                choices=[SimpleNamespace(finish_reason="stop", message=SimpleNamespace(content=content))],
                usage=SimpleNamespace(prompt_tokens=900, completion_tokens=120, total_tokens=1020))
        return SimpleNamespace(chat=SimpleNamespace(completions=SimpleNamespace(create=create)))

    def test_question_returns_citation_on_the_clause_page(self):
        response = TestClient(app).post("/api/chat/query", json={"query": QUESTION})

        self.assertEqual(response.status_code, 200, response.text)
        body = response.json()
        self.assertFalse(body["no_results"])
        self.assertEqual(body["understood_question"], QUESTION)
        self.assertIn("Pages: 1–2", self.prompts[0][1]["content"])
        self.assertNotIn("HDFC", self.prompts[0][1]["content"])  # bank filter: SBI (+RBI) only

        citation = body["citations"][0]
        self.assertEqual(citation["page"], 2)  # the page the clause is on, not the parent's first page
        self.assertEqual(citation["display_title"], "ATM Service Charges")
        self.assertEqual(citation["document_name"], SBI_DOC)
        self.assertFalse(citation["is_upload"])
        self.assertEqual(citation["effective_date"], "2023-02-28")  # from the "280223-" file-name prefix

        self.assertEqual(body["llm_usage"]["llm_calls"], 1)
        self.assertEqual(body["llm_usage"]["total_tokens"], 1020)


if __name__ == "__main__":
    unittest.main()

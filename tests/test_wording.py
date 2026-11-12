"""User-facing wording agreed in the end-user review (kept exact on purpose)."""

import json
import unittest
from unittest.mock import patch

from backend.agent import graph
from backend.api import chat, upload
from backend.generation import answer, llm_client
from backend.generation.prompts import DEFAULT_DISCLAIMER
from backend.language.sarvam import LANGUAGE_PROMPT
from backend.retrieval.context import build_context


class WordingTests(unittest.TestCase):
    def test_answer_messages(self):
        self.assertEqual(answer.NO_RESULTS_ANSWER,
                         "I couldn't find this in the documents I have. My documents cover only some products of "
                         "each bank, so this may simply not be included. Please check the bank's official "
                         "service-charges page or ask its customer care. If you have the bank's document as a PDF, "
                         "you can attach it here.")
        self.assertEqual(answer.UNVERIFIED_ANSWER,
                         "I found related pages but couldn't confirm an exact answer from them, so I won't guess. "
                         "Try asking more specifically (bank, account type, the charge name), or check with the "
                         "bank.")
        self.assertEqual(graph.NOT_VERIFIED_ANSWER, answer.UNVERIFIED_ANSWER)
        self.assertEqual(DEFAULT_DISCLAIMER, "This is based on the quoted pages only and may not be the full or "
                                             "latest rule. Confirm with your bank before acting.")
        self.assertEqual(LANGUAGE_PROMPT,
                         "Which language should I answer in? / मैं किस भाषा में जवाब दूँ? / "
                         "எந்த மொழியில் பதில் வேண்டும்?")

    def test_error_messages(self):
        self.assertEqual(chat.TIMEOUT_DETAIL, "This is taking longer than usual. Please try again in a minute.")
        self.assertEqual(chat.LANGUAGE_DETAIL,
                         "Hindi/Tamil translation is unavailable right now. Please try again, or ask in English.")
        self.assertEqual(chat.FAILURE_DETAIL, "Something went wrong while answering. Please try again.")
        self.assertEqual(upload.TIMEOUT_DETAIL,
                         "This PDF is taking too long to read. Try a smaller file, or only the pages you need.")
        self.assertEqual(upload.UNREADABLE_DETAIL,
                         "I couldn't read any text in this PDF. If it is a scanned copy or a photo, I can't read it "
                         "yet. Try the PDF your bank emailed you or the one downloaded from net banking.")

    def test_verified_answer_uses_the_fixed_disclaimer_not_the_model_one(self):
        text = "SBI requires a minimum balance of Rs. 1,000."
        context = build_context("q", [{"institution": "SBI", "document_name": "fees.pdf", "page": 0,
                                       "parent_id": "p", "child_id": "c", "parent_text": text, "child_text": text}])
        raw = json.dumps({"answer_found": True, "answer": text, "disclaimer": "Model's own words.",
                          "citations": [{"bank": "SBI", "document_name": "fees.pdf", "page": 1,
                                         "clause_text": text}]})
        with patch.object(llm_client, "generate_response", return_value=raw):
            result = answer.run_response("q", context)
        self.assertEqual(result["disclaimer"], DEFAULT_DISCLAIMER)


if __name__ == "__main__":
    unittest.main()

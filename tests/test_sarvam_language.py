"""Offline contract tests for the Sarvam adapter.

These use an SDK-shaped fake client so they do not require credentials or make
billable network requests.
"""

import base64
import unittest
from types import SimpleNamespace

from backend.language import sarvam


class _FakeText:
    def translate(self, **kwargs):
        return SimpleNamespace(translated_text=f"translated:{kwargs['input']}")


class _FakeSpeechToText:
    def transcribe(self, **kwargs):
        return SimpleNamespace(transcript="What is the interest rate?", language_code="ta-IN")


class _FakeTextToSpeech:
    def convert(self, **kwargs):
        return SimpleNamespace(audios=[base64.b64encode(b"RIFFfake-wav").decode("ascii")])


class _FakeClient:
    text = _FakeText()
    speech_to_text = _FakeSpeechToText()
    text_to_speech = _FakeTextToSpeech()


class SarvamLanguageTests(unittest.TestCase):
    def setUp(self):
        self.old_client = sarvam._client
        sarvam._client = _FakeClient()
        sarvam._logged_response_types.clear()

    def tearDown(self):
        sarvam._client = self.old_client

    def test_detects_supported_single_script_languages(self):
        self.assertEqual(sarvam.detect_text_language("What is the interest rate?"), sarvam.ENGLISH)
        self.assertEqual(sarvam.detect_text_language("ब्याज दर क्या है?"), sarvam.HINDI)
        self.assertEqual(sarvam.detect_text_language("வட்டி விகிதம் என்ன?"), sarvam.TAMIL)

    def test_code_mixed_text_uses_the_indic_language(self):
        self.assertEqual(sarvam.detect_text_language("BSBD கணக்கு minimum balance எவ்வளவு?"), sarvam.TAMIL)
        self.assertEqual(sarvam.detect_text_language("BSBD खाते में minimum balance कितना है?"), sarvam.HINDI)
        self.assertEqual(sarvam.detect_text_language("SBI ATM கட்டணம் என்ன?"), sarvam.TAMIL)

    def test_mostly_english_with_one_indic_word_asks(self):
        with self.assertRaises(sarvam.LanguageDetectionError):
            sarvam.detect_text_language("What is the minimum balance for BSBD account in SBI என்ன")

    def test_tamil_and_hindi_together_ask(self):
        with self.assertRaises(sarvam.LanguageDetectionError):
            sarvam.detect_text_language("வட்டி விகிதம் क्या है?")

    def test_romanised_hindi_is_treated_as_english(self):
        # Known limitation: Hinglish is Latin script.
        self.assertEqual(sarvam.detect_text_language("minimum balance kitna hai?"), sarvam.ENGLISH)

    def test_ambiguous_text_requires_a_user_choice(self):
        with self.assertRaises(sarvam.LanguageDetectionError) as error:
            sarvam.detect_text_language("12345?!")
        self.assertEqual(str(error.exception), sarvam.LANGUAGE_PROMPT)

    def test_translation_speech_to_text_and_text_to_speech_contracts(self):
        self.assertEqual(
            sarvam.translate_text("வணக்கம்", sarvam.TAMIL, sarvam.ENGLISH),
            "translated:வணக்கம்",
        )
        self.assertEqual(
            sarvam.speech_to_text_translate(b"fake audio"),
            {"text": "What is the interest rate?", "detected_language": sarvam.TAMIL},
        )
        self.assertEqual(sarvam.text_to_speech("வணக்கம்", sarvam.TAMIL), b"RIFFfake-wav")


    def test_low_confidence_voice_keeps_translated_text_for_language_confirmation(self):
        class LowConfidenceSpeech:
            def transcribe(self, **kwargs):
                return SimpleNamespace(
                    transcript="What is the minimum balance?",
                    language_code="ta-IN",
                    language_probability=0.2,
                )

        sarvam._client = SimpleNamespace(speech_to_text=LowConfidenceSpeech())
        with self.assertRaises(sarvam.LanguageDetectionError) as error:
            sarvam.speech_to_text_translate(b"fake audio")
        self.assertEqual(error.exception.english_text, "What is the minimum balance?")


class SarvamConfigurationTests(unittest.TestCase):
    def test_placeholder_key_counts_as_not_configured(self):
        from unittest.mock import patch

        from config import settings

        with patch.object(sarvam, "_client", None), \
                patch.object(settings, "SARVAM_API_KEY", sarvam.PLACEHOLDER_KEY), \
                self.assertRaises(sarvam.SarvamLanguageError):
            sarvam._get_client()


if __name__ == "__main__":
    unittest.main()

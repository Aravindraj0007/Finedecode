"""Offline checks for Sarvam timeout handling (no network, fake SDK client)."""

import time
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from backend.services import sarvam_language as sarvam
from config import settings

SLOW_SECONDS = 0.3
TIMEOUT_SECONDS = 0.05


class _FlakyText:
    """Times out on the first `slow_calls` calls, then answers immediately."""

    def __init__(self, slow_calls: int):
        self.slow_calls = slow_calls
        self.calls = 0

    def translate(self, **kwargs):
        self.calls += 1
        if self.calls <= self.slow_calls:
            time.sleep(SLOW_SECONDS)
        return SimpleNamespace(translated_text=f"translated:{kwargs['input']}")


class _SlowTextToSpeech:
    def __init__(self):
        self.calls = 0

    def convert(self, **kwargs):
        self.calls += 1
        time.sleep(SLOW_SECONDS)
        return SimpleNamespace(audios=[])


class SarvamTimeoutTests(unittest.TestCase):
    def setUp(self):
        old_client = sarvam._client
        self.addCleanup(setattr, sarvam, "_client", old_client)
        timeout_patch = patch.object(settings, "SARVAM_TIMEOUT_SECONDS", TIMEOUT_SECONDS)
        timeout_patch.start()
        self.addCleanup(timeout_patch.stop)

    def test_translate_retries_once_after_a_timeout(self):
        text = _FlakyText(slow_calls=1)
        sarvam._client = SimpleNamespace(text=text)
        self.assertEqual(sarvam.translate_text("வணக்கம்", sarvam.TAMIL, sarvam.ENGLISH), "translated:வணக்கம்")
        self.assertEqual(text.calls, 2)

    def test_translate_gives_up_after_the_single_retry(self):
        text = _FlakyText(slow_calls=5)
        sarvam._client = SimpleNamespace(text=text)
        with self.assertRaises(sarvam.SarvamLanguageError) as error:
            sarvam.translate_text("வணக்கம்", sarvam.TAMIL, sarvam.ENGLISH)
        self.assertEqual(str(error.exception), "Translation timed out. Please try again.")
        self.assertEqual(text.calls, 2)

    def test_text_to_speech_is_not_retried(self):
        tts = _SlowTextToSpeech()
        sarvam._client = SimpleNamespace(text_to_speech=tts)
        with self.assertRaises(sarvam.SarvamLanguageError):
            sarvam.text_to_speech("hello", sarvam.ENGLISH)
        time.sleep(SLOW_SECONDS)  # let the abandoned call finish before counting
        self.assertEqual(tts.calls, 1)

    def test_calls_share_one_executor(self):
        sarvam._client = SimpleNamespace(text=_FlakyText(slow_calls=0))
        with patch.object(sarvam, "ThreadPoolExecutor") as new_pool:
            sarvam.translate_text("வணக்கம்", sarvam.TAMIL, sarvam.ENGLISH)
        new_pool.assert_not_called()


if __name__ == "__main__":
    unittest.main()

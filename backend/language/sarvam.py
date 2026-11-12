"""Sarvam AI language and speech adapter for FinDecode.

The RAG pipeline always receives English.  This module normalizes supported
English, Hindi, and Tamil user input to English and restores the answer to the
user's language afterwards.  It deliberately has no RAG dependencies.
"""

from __future__ import annotations

import base64
import contextvars
import logging
import re
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from concurrent.futures import TimeoutError as FuturesTimeoutError
from dataclasses import dataclass
from io import BytesIO
from threading import Lock
from typing import Any

from config import settings

logger = logging.getLogger(__name__)

ENGLISH = "en-IN"
HINDI = "hi-IN"
TAMIL = "ta-IN"
SUPPORTED_LANGUAGES = {ENGLISH, HINDI, TAMIL}
LANGUAGE_NAMES = {ENGLISH: "English", HINDI: "Hindi", TAMIL: "Tamil"}
LANGUAGE_PROMPT = "Which language should I answer in? / मैं किस भाषा में जवाब दूँ? / எந்த மொழியில் பதில் வேண்டும்?"
MAYURA_MAX_CHARS = 1_000
MIN_VOICE_LANGUAGE_CONFIDENCE = 0.70
# Code-mixed text counts as Tamil/Hindi when at least this share of its letters
# (script code points, including vowel signs) is Indic.  0.20 accepts Indic
# sentences with English bank terms ("BSBD கணக்கு minimum balance எவ்வளவு?" is
# 0.42) and typical mixed questions ("SBI ATM charges என்ன?" is 0.24, "SBI ATM
# कितने free transactions हैं?" is 0.27): users who type any Indic question word
# usually want the answer in that language. Below 0.20 we ask.
MIN_INDIC_LETTER_SHARE = 0.20

# The value in .env.example, i.e. "not configured".
PLACEHOLDER_KEY = "your_sarvam_api_key_here"

_TAMIL_RE = re.compile(r"[\u0B80-\u0BFF]")
_HINDI_RE = re.compile(r"[\u0900-\u097F]")
_LATIN_RE = re.compile(r"[A-Za-z]")
_client: Any | None = None
_client_lock = Lock()
_logged_response_types: set[str] = set()
# One shared pool for all Sarvam calls instead of a new pool per call.
_executor = ThreadPoolExecutor(max_workers=8, thread_name_prefix="sarvam")
# Translation is retried once on timeout: a transient 30 s stall was observed.
TRANSLATE_TIMEOUT_RETRIES = 1


class SarvamLanguageError(RuntimeError):
    """A Sarvam request could not be completed safely."""


class LanguageDetectionError(SarvamLanguageError):
    """The source language was absent, unsupported, or ambiguous."""

    def __init__(self, message: str, english_text: str | None = None):
        super().__init__(message)
        self.english_text = english_text


@dataclass(frozen=True)
class PreparedInput:
    english_text: str
    original_language: str
    original_text: str | None = None


def _get_client() -> Any:
    """Return the one shared SDK client, creating it only when needed."""
    global _client
    if _client is None:
        with _client_lock:
            if _client is None:
                key = settings.SARVAM_API_KEY.strip()
                if not key or key == PLACEHOLDER_KEY:
                    raise SarvamLanguageError(
                        "Sarvam AI is not configured. Set SARVAM_API_KEY in the local .env file."
                    )
                from sarvamai import SarvamAI

                _client = SarvamAI(api_subscription_key=key)
    return _client


def _log_response_shape_once(operation: str, response: Any) -> None:
    """Record SDK response fields once, without logging user content or secrets."""
    if operation in _logged_response_types:
        return
    _logged_response_types.add(operation)
    fields = sorted(getattr(response, "model_fields", {}).keys())
    if not fields:
        fields = sorted(vars(response).keys()) if hasattr(response, "__dict__") else []
    logger.info("Sarvam %s response type=%s fields=%s", operation, type(response).__name__, fields)


def _call_with_timeout(operation: str, request: Callable[[], Any], retries: int = 0) -> Any:
    """Bound an SDK call even when the SDK does not expose HTTP timeout options.

    A timed-out call cannot be killed; its worker thread finishes in the
    background.  The shared executor caps how many such threads can exist.
    """
    for attempt in range(retries + 1):
        # copy_context() keeps the request_id on log lines written by the SDK call.
        future = _executor.submit(contextvars.copy_context().run, request)
        try:
            return future.result(timeout=settings.SARVAM_TIMEOUT_SECONDS)
        except FuturesTimeoutError as exc:
            future.cancel()
            if attempt < retries:
                logger.warning("Sarvam %s timed out; retrying (attempt %d)", operation, attempt + 2)
                continue
            raise SarvamLanguageError(f"{operation} timed out. Please try again.") from exc


def detect_text_language(text: str) -> str:
    """Detect English, Hindi, or Tamil from the script of the letters typed.

    Indian users often mix English banking terms into Tamil/Hindi
    ("BSBD கணக்கு என்ன?"), so an Indic script wins when its characters are at
    least MIN_INDIC_LETTER_SHARE of all letters.  Still ambiguous (the caller
    asks the user): no letters at all, both Tamil and Devanagari present, or
    only a little Indic text inside mostly-English input.

    Known limitation: romanised Hindi/Tamil ("minimum balance kitna hai") is
    Latin script, so it is detected as English.
    """
    if not text or not text.strip():
        raise LanguageDetectionError(LANGUAGE_PROMPT)

    tamil = len(_TAMIL_RE.findall(text))
    hindi = len(_HINDI_RE.findall(text))
    latin = len(_LATIN_RE.findall(text))
    letters = tamil + hindi + latin
    if letters == 0 or (tamil and hindi):
        raise LanguageDetectionError(LANGUAGE_PROMPT)
    if not tamil and not hindi:
        return ENGLISH

    language, indic = (TAMIL, tamil) if tamil else (HINDI, hindi)
    if indic / letters >= MIN_INDIC_LETTER_SHARE:
        return language
    raise LanguageDetectionError(LANGUAGE_PROMPT)


def _validated_language(language_code: str | None) -> str:
    if language_code not in SUPPORTED_LANGUAGES:
        raise LanguageDetectionError(LANGUAGE_PROMPT)
    return language_code


def _translation_chunks(text: str) -> list[str]:
    """Keep each Mayura request within its documented 1,000-character limit."""
    if len(text) <= MAYURA_MAX_CHARS:
        return [text]

    chunks: list[str] = []
    remainder = text.strip()
    while remainder:
        if len(remainder) <= MAYURA_MAX_CHARS:
            chunks.append(remainder)
            break
        boundary = max(
            remainder.rfind(mark, 0, MAYURA_MAX_CHARS + 1)
            for mark in (". ", "? ", "! ", "।", "\n", " ")
        )
        boundary = boundary if boundary > 0 else MAYURA_MAX_CHARS
        chunks.append(remainder[:boundary].strip())
        remainder = remainder[boundary:].strip()
    return chunks


def translate_text(text: str, source_lang: str, target_lang: str) -> str:
    """Translate text with Mayura v1 and return only the translated text."""
    source_lang = _validated_language(source_lang)
    target_lang = _validated_language(target_lang)
    if source_lang == target_lang:
        return text
    try:
        translations = []
        for chunk in _translation_chunks(text):
            response = _call_with_timeout("Translation", lambda: _get_client().text.translate(
                input=chunk, source_language_code=source_lang, target_language_code=target_lang,
                model="mayura:v1", mode="formal"), retries=TRANSLATE_TIMEOUT_RETRIES)
            _log_response_shape_once("translation", response)
            translated = getattr(response, "translated_text", None)
            if not isinstance(translated, str) or not translated.strip():
                raise ValueError("Sarvam returned no translated_text")
            translations.append(translated.strip())
        return "\n".join(translations)
    except SarvamLanguageError:
        raise
    except Exception as exc:
        logger.exception("Sarvam translation failed")
        raise SarvamLanguageError("Translation failed. Please try again.") from exc


def speech_to_text_translate(
    audio_bytes: bytes,
    filename: str = "audio.wav",
    preferred_language: str | None = None,
) -> dict[str, str]:
    """Translate supported speech to English, optionally using a user choice."""
    if not audio_bytes:
        raise SarvamLanguageError("The uploaded audio is empty.")
    preferred_language = _validated_language(preferred_language) if preferred_language else None
    try:
        audio_file = BytesIO(audio_bytes)
        audio_file.name = filename
        response = _call_with_timeout("Speech recognition", lambda: _get_client().speech_to_text.transcribe(
            file=audio_file,
            model="saaras:v3",
            mode="translate",
            language_code=preferred_language or "unknown",
        ))
        _log_response_shape_once("speech_to_text", response)
        transcript = getattr(response, "transcript", None)
        language = preferred_language or _validated_language(getattr(response, "language_code", None))
        confidence = getattr(response, "language_probability", None)
        if not isinstance(transcript, str) or not transcript.strip():
            raise ValueError("Sarvam returned no transcript")
        if not preferred_language and isinstance(confidence, (int, float)) and confidence < MIN_VOICE_LANGUAGE_CONFIDENCE:
            # Saaras has already produced English text in translate mode. Keep
            # it so language confirmation can continue without re-uploading or
            # re-transcribing the recording.
            raise LanguageDetectionError(LANGUAGE_PROMPT, english_text=transcript.strip())
        return {"text": transcript.strip(), "detected_language": language}
    except LanguageDetectionError:
        raise
    except SarvamLanguageError:
        raise
    except Exception as exc:
        logger.exception("Sarvam speech-to-text failed")
        raise SarvamLanguageError("Speech recognition failed. Please try again.") from exc


def text_to_speech(text: str, language_code: str, speaker: str = "shubh") -> bytes:
    """Create WAV audio with Bulbul v3 and decode the SDK base64 payload."""
    language_code = _validated_language(language_code)
    try:
        response = _call_with_timeout("Speech generation", lambda: _get_client().text_to_speech.convert(
            text=text, language_code=language_code, speaker=speaker, model="bulbul:v3", output_audio_codec="wav"))
        _log_response_shape_once("text_to_speech", response)
        audios = getattr(response, "audios", None)
        if not isinstance(audios, list) or not audios:
            raise ValueError("Sarvam returned no audio")
        first_audio = audios[0]
        return first_audio if isinstance(first_audio, bytes) else base64.b64decode(first_audio)
    except SarvamLanguageError:
        raise
    except Exception as exc:
        logger.exception("Sarvam text-to-speech failed")
        raise SarvamLanguageError("Speech generation failed. Please try again.") from exc


def prepare_text_input(text: str, preferred_language: str | None = None) -> PreparedInput:
    """Detect a text query and translate it to English when needed."""
    source_language = _validated_language(preferred_language) if preferred_language else detect_text_language(text)
    english_text = text.strip() if source_language == ENGLISH else translate_text(text, source_language, ENGLISH)
    return PreparedInput(english_text=english_text, original_language=source_language, original_text=text)


def prepare_voice_input(
    audio_bytes: bytes,
    filename: str = "audio.wav",
    preferred_language: str | None = None,
) -> PreparedInput:
    """Recognize voice and return its English representation for RAG."""
    result = speech_to_text_translate(audio_bytes, filename, preferred_language)
    return PreparedInput(english_text=result["text"], original_language=result["detected_language"])


def localize_answer(answer: str, language_code: str) -> str:
    """Return the English answer unchanged or translate it back to the source language."""
    language_code = _validated_language(language_code)
    return answer if language_code == ENGLISH else translate_text(answer, ENGLISH, language_code)

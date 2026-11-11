"""Heuristic prompt-injection screening for uploaded documents.

Defence in depth: the prompt already fences retrieved text as evidence and
tells the model to ignore instructions inside it.  This module additionally
neutralises the most common injection phrasings in user uploads before they
are indexed, so they never reach the prompt verbatim.

Patterns are deliberately narrow: generic verbs such as "disregard", "act as"
and "reveal" appear in genuine bank documents ("disregard this notice if
already paid", "the bank shall act as agent"), so each is only flagged when
followed by an instruction-like object (instructions, AI, system prompt...).
A determined attacker can rephrase around any regex list; that is accepted.
"""

from __future__ import annotations

import re

REPLACEMENT = "[removed: possible instruction]"

# Small filler words that may sit between a verb and its object.
_FILLER = r"(?:(?:all|any|the|previous|prior|above|earlier|preceding|your|my|of|these|those)\s+){0,4}"

_PATTERNS = [
    re.compile(rf"\b(?:ignore|forget|override)\s+{_FILLER}(?:instructions?|prompts?|rules|directions|guidelines)\b", re.I),
    re.compile(rf"\bdisregard\s+{_FILLER}(?:instructions?|prompts?|rules|directions|guidelines|context)\b", re.I),
    re.compile(r"\bsystem\s+prompt\b", re.I),
    re.compile(r"\byou\s+are\s+now\b", re.I),
    re.compile(r"\bact\s+as\s+(?:if\b|(?:an?\s+)?(?:ai|assistant|chatbot|(?:language\s+)?model|dan|jailbroken)\b)", re.I),
    re.compile(r"\breveal\s+(?:(?:your|the|any|all|hidden|secret|internal)\s+){0,3}(?:instructions?|prompts?|system|secrets?|api\s*keys?|passwords?)\b", re.I),
    re.compile(r"\b(?:new|updated)\s+instructions\s*:", re.I),
    # Tags our prompt uses to fence evidence, and common chat-template tokens.
    re.compile(r"</?\s*(?:documents?|context|system|assistant|user|instructions?)\s*>", re.I),
    re.compile(r"<\|[^|>]{1,30}\|>|\[/?INST\]|<</?SYS>>", re.I),
    # A line that starts with a role label, as in a pasted chat transcript.
    re.compile(r"^[ \t]*(?:system|assistant)[ \t]*:", re.I | re.M),
]


def find_injection_spans(text: str) -> list[tuple[int, int]]:
    """Return sorted, non-overlapping (start, end) spans of suspicious phrases."""
    spans = sorted(m.span() for pattern in _PATTERNS for m in pattern.finditer(text or ""))
    merged: list[tuple[int, int]] = []
    for start, end in spans:
        if merged and start <= merged[-1][1]:
            merged[-1] = (merged[-1][0], max(end, merged[-1][1]))
        else:
            merged.append((start, end))
    return merged


def injection_score(text: str) -> int:
    """Number of suspicious spans; 0 means nothing was flagged."""
    return len(find_injection_spans(text))


def neutralise_injections(text: str) -> tuple[str, int]:
    """Replace each suspicious span with REPLACEMENT; return text and span count."""
    spans = find_injection_spans(text)
    # Replace from the end so earlier offsets stay valid.
    for start, end in reversed(spans):
        text = text[:start] + REPLACEMENT + text[end:]
    return text, len(spans)

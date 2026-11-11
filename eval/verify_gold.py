"""Check the gold set against the PDFs in data/raw before trusting any metric.

For every question with an expected document, the evidence string must occur on
one of its expected pages. Matching ignores case, spacing and punctuation, so
currency-symbol noise from PDF extraction (₹ vs ` vs A) does not matter.

Usage:  python eval/verify_gold.py
"""

from __future__ import annotations

import json
import re
import sys
from functools import lru_cache
from pathlib import Path

from pypdf import PdfReader

RAW_DIR = Path("data/raw")
QUESTIONS = Path("eval/questions.jsonl")


def normalise(text: str) -> str:
    return re.sub(r"[^0-9a-z]+", "", text.lower())


@lru_cache(maxsize=None)
def page_texts(document_name: str) -> list[str]:
    matches = list(RAW_DIR.rglob(document_name))
    if len(matches) != 1:
        raise FileNotFoundError(f"{document_name!r}: found {len(matches)} files in {RAW_DIR}")
    return [normalise(page.extract_text() or "") for page in PdfReader(matches[0]).pages]


def load_questions(path: Path = QUESTIONS) -> list[dict]:
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


def main() -> int:
    problems = 0
    for q in load_questions():
        if not q["expected_doc"]:
            continue
        try:
            pages = page_texts(q["expected_doc"])
        except FileNotFoundError as exc:
            print(f"[FAIL] {q['id']}: {exc}")
            problems += 1
            continue
        for evidence in q["evidence"]:
            needle = normalise(evidence)
            found_on = [i for i, text in enumerate(pages, 1) if needle in text]
            ok = any(page in found_on for page in q["expected_pages"])
            problems += not ok
            extra = sorted(set(found_on) - set(q["expected_pages"]))
            note = f" (also on pages {extra})" if extra else ""
            print(f"[{'OK' if ok else 'FAIL'}] {q['id']}: {evidence[:50]!r} expected {q['expected_pages']} found {found_on}{note}")
    print(f"\n{problems} problem(s)")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())

"""Render data/corpus/documents.jsonl into text PDFs under data/raw/<folder>/.

This gives the ingestion pipeline real multi-page PDFs again, with known page
boundaries, so page-level citations can be evaluated. Pagination is produced by
the renderer (A4, 10pt), so page numbers refer to THESE PDFs only.

Usage:
    python scripts/build_raw_pdfs.py [--corpus data/corpus/documents.jsonl] [--out data/raw]
"""

from __future__ import annotations

import argparse
import json
import os
import unicodedata
from pathlib import Path

from fpdf import FPDF

# A Unicode font is required for the rupee sign. The fallback font adds Devanagari
# (a few bilingual documents). Paths can be overridden for non-Windows machines.
MAIN_FONT = os.environ.get("CORPUS_FONT", "C:/Windows/Fonts/arial.ttf")
FALLBACK_FONT = os.environ.get("CORPUS_FALLBACK_FONT", "C:/Windows/Fonts/Nirmala.ttc")


def clean_for_pdf(text: str) -> str:
    """Drop control and private-use characters (PDF-extraction junk) that no font can draw."""
    keep = []
    for ch in text:
        category = unicodedata.category(ch)
        if ch in "\n\t" or not (category.startswith("C")):
            keep.append(ch)
    return "".join(keep).replace("\t", "    ")


def render(text: str, destination: Path) -> int:
    pdf = FPDF(format="A4")
    pdf.set_auto_page_break(auto=True, margin=15)
    pdf.add_font("Main", fname=MAIN_FONT)
    if Path(FALLBACK_FONT).exists():
        pdf.add_font("Fallback", fname=FALLBACK_FONT, collection_font_number=0)
        pdf.set_fallback_fonts(["Fallback"])
    pdf.set_font("Main", size=10)
    pdf.add_page()
    pdf.multi_cell(w=0, h=5, text=clean_for_pdf(text))
    destination.parent.mkdir(parents=True, exist_ok=True)
    pdf.output(str(destination))
    return pdf.page


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--corpus", default="data/corpus/documents.jsonl")
    parser.add_argument("--out", default="data/raw")
    args = parser.parse_args()

    total_pages = 0
    with open(args.corpus, encoding="utf-8") as handle:
        for line in handle:
            doc = json.loads(line)
            pages = render(doc["text"], Path(args.out) / doc["folder"] / doc["document_name"])
            total_pages += pages
            print(f"{pages:4d} pages  {doc['folder']}/{doc['document_name']}")
    print(f"Total pages: {total_pages}")


if __name__ == "__main__":
    main()

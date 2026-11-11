"""Rebuild document text from an existing Qdrant index into data/corpus/documents.jsonl.

Why this exists: the original bank PDFs (data/raw/) were never committed, but
every parent chunk's full text is stored in the Qdrant payloads. Parents were
cut sequentially (IDs ..._P0001, _P0002, ...) with a 200-char overlap, so
ordering them and removing the overlap gives back each document's text.

Limits (be honest about them): original page boundaries and layout are lost,
and the splitter dropped some whitespace at cut points. Page numbers used by the
evaluation refer to the PDFs rendered from this corpus, not the banks' originals.

Usage:
    python scripts/export_corpus_from_index.py --qdrant-path ./qdrant_db
"""

from __future__ import annotations

import argparse
import json
import re
from collections import defaultdict
from pathlib import Path

from qdrant_client import QdrantClient

# Inverse of config.FOLDER_TO_INSTITUTION, so ingestion maps folders back to the same codes.
INSTITUTION_TO_FOLDER = {
    "SBI": "sbi", "HDFC": "hdfc", "ICICI": "icici", "AXIS": "axis bank",
    "KOTAK": "kotak_mahindra", "BOB": "bob_reduced", "CANARA": "canara_bank",
    "UNION": "union bank of india", "INDIAN_BANK": "indian bank", "RBI": "rbi",
}
_PARENT_INDEX = re.compile(r"_P(\d+)$")


def merge_with_overlap(previous: str, following: str, max_overlap: int = 400, min_overlap: int = 20) -> str:
    """Append `following` to `previous`, dropping the longest exact overlap between them."""
    upper = min(max_overlap, len(previous), len(following))
    for size in range(upper, min_overlap - 1, -1):
        if previous.endswith(following[:size]):
            return previous + following[size:]
    return previous + "\n\n" + following


def load_parents(qdrant_path: str, collection: str) -> dict[tuple[str, str], dict[int, str]]:
    client = QdrantClient(path=qdrant_path)
    parents: dict[tuple[str, str], dict[int, str]] = defaultdict(dict)
    offset = None
    while True:
        points, offset = client.scroll(collection, limit=1000, offset=offset, with_payload=True, with_vectors=False)
        for point in points:
            p = point.payload
            match = _PARENT_INDEX.search(p["parent_id"])
            parents[(p["institution"], p["document_name"])][int(match.group(1))] = p["parent_text"]
        if offset is None:
            break
    client.close()
    return parents


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--qdrant-path", default="./qdrant_db")
    parser.add_argument("--collection", default="bank_knowledge")
    parser.add_argument("--out", default="data/corpus/documents.jsonl")
    args = parser.parse_args()

    parents = load_parents(args.qdrant_path, args.collection)
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    with out.open("w", encoding="utf-8") as handle:
        for (institution, document_name), by_index in sorted(parents.items()):
            ordered = [by_index[i] for i in sorted(by_index)]
            missing = sorted(set(range(1, max(by_index) + 1)) - set(by_index))
            text = ordered[0]
            for chunk in ordered[1:]:
                text = merge_with_overlap(text, chunk)
            record = {
                "institution": institution,
                "folder": INSTITUTION_TO_FOLDER.get(institution, institution.lower()),
                "document_name": document_name,
                "parent_count": len(ordered),
                "missing_parent_indices": missing,
                "text": text,
            }
            handle.write(json.dumps(record, ensure_ascii=False) + "\n")
    print(f"Wrote {len(parents)} documents to {out}")


if __name__ == "__main__":
    main()

"""Ingest every PDF under RAW_DATA_DIR (one sub-folder per institution) into Qdrant.

Runs in a single process so the embedding model is loaded once.

Usage:
    python scripts/ingest_all.py            # all folders
    python scripts/ingest_all.py sbi rbi    # only these folders
Set QDRANT_PATH to build the index somewhere other than ./qdrant_db.
"""

from __future__ import annotations

import logging
import os
import sys
import time
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from backend.ingestion.ingest_pipeline import ingest_document  # noqa: E402
from config import settings  # noqa: E402


def main(folders: list[str]) -> int:
    logging.basicConfig(level=logging.WARNING, format="[%(levelname)s] %(name)s: %(message)s")
    raw_dir = Path(settings.RAW_DATA_DIR)
    selected = folders or sorted(d.name for d in raw_dir.iterdir() if d.is_dir())
    started, failures, vectors = time.perf_counter(), 0, 0
    for folder in selected:
        for pdf in sorted((raw_dir / folder).rglob("*.pdf")):
            result = ingest_document(pdf, folder_name=folder, collection_name=settings.QDRANT_BANK_COLLECTION)
            ok = result["status"] == "success"
            failures += not ok
            vectors += result["vectors_upserted"]
            print(f"[{'OK' if ok else 'FAIL'}] {folder}/{pdf.name}: {result['message']}", flush=True)
    print(f"Done: {vectors} vectors, {failures} failures, {time.perf_counter() - started:.0f}s -> {settings.QDRANT_PATH}")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))

"""Ingest every PDF under RAW_DATA_DIR (one sub-folder per institution) into Qdrant.

Runs in a single process so the embedding model is loaded once.

Usage:
    python scripts/ingest_all.py              # all folders
    python scripts/ingest_all.py sbi rbi      # only these folders
    python scripts/ingest_all.py --recreate   # delete the bank collection first, then ingest all
Set QDRANT_PATH to build the index somewhere other than ./qdrant_db.
Stop the API first: embedded Qdrant allows only one process per storage folder.
"""

from __future__ import annotations

import argparse
import logging
import os
import sys
import time
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from backend.ingestion.ingest_pipeline import ingest_document  # noqa: E402
from backend.retrieval.qdrant_store import delete_collection  # noqa: E402
from config import settings  # noqa: E402


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(description="Ingest data/raw PDFs into Qdrant.")
    parser.add_argument("folders", nargs="*", help="folders under RAW_DATA_DIR (default: all)")
    parser.add_argument("--recreate", action="store_true",
                        help="delete the bank collection first (use after changing the embedder or chunking)")
    args = parser.parse_args(argv)

    logging.basicConfig(level=logging.WARNING, format="[%(levelname)s] %(name)s: %(message)s")
    if args.recreate:
        print(f"Deleting collection '{settings.QDRANT_BANK_COLLECTION}' at {settings.QDRANT_PATH} ...", flush=True)
        delete_collection(settings.QDRANT_BANK_COLLECTION)

    raw_dir = Path(settings.RAW_DATA_DIR)
    selected = args.folders or sorted(d.name for d in raw_dir.iterdir() if d.is_dir())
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

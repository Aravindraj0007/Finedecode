# =============================================================================
# FinDecode - Rebuild Embeddings Script
# =============================================================================
# Deletes the bank knowledge collection and re-ingests every folder under
# RAW_DATA_DIR from scratch. Useful when the embedding model, the chunking
# strategy or the Qdrant data changes.
#
# Usage:
#   python scripts/rebuild_embeddings.py
#
# WARNING: This DELETES all vectors in the QDRANT_BANK_COLLECTION collection
# before re-ingesting. Stop the API first: embedded Qdrant allows only one
# process to open the storage folder.
# =============================================================================

from __future__ import annotations

import os
import sys

# Add the project root to sys.path so backend modules can be imported.
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from backend.rag.qdrant_manager import delete_collection  # noqa: E402
from config import settings  # noqa: E402
from scripts import ingest_all  # noqa: E402


def main() -> int:
    """Delete the bank collection, then re-ingest all folders. Returns an exit code."""
    print(f"Deleting collection '{settings.QDRANT_BANK_COLLECTION}' at {settings.QDRANT_PATH} ...", flush=True)
    delete_collection(settings.QDRANT_BANK_COLLECTION)
    # An empty folder list means "every folder under RAW_DATA_DIR".
    return ingest_all.main([])


if __name__ == "__main__":
    sys.exit(main())

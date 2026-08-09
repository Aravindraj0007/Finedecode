# =============================================================================
# FinDecode - Rebuild Embeddings Script
# =============================================================================
# This script re-generates all vector embeddings and rebuilds the Qdrant
# collections from scratch. Useful when:
#
#   - The embedding model is changed or updated.
#   - The chunking strategy is modified.
#   - The Qdrant database becomes corrupted.
#   - A clean rebuild of the knowledge base is needed.
#
# Usage:
#   python scripts/rebuild_embeddings.py
#
# What it does:
#   1. Deletes the existing Qdrant "bank_knowledge" collection.
#   2. Re-creates the collection with the correct vector configuration.
#   3. Re-processes all documents in data/raw/ through the full pipeline.
#   4. Stores fresh embeddings in the new collection.
#
# WARNING: This script will DELETE all existing vector data in the
# bank_knowledge collection. Use with caution.
#
# Dependencies:
#   - backend.rag.qdrant_manager         : Collection deletion & creation
#   - backend.ingestion.ingest_pipeline  : Re-ingestion
#   - backend.utils.logger               : Logging
# =============================================================================

import sys
import os

# -------------------------------------------------------------------------
# Add the project root to sys.path so backend modules can be imported.
# -------------------------------------------------------------------------
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


def main():
    """
    Main entry point for the rebuild_embeddings script.

    Deletes and rebuilds the bank_knowledge Qdrant collection.

    TODO: Implement the following steps:
        1. Import qdrant_manager and ingest_pipeline.
        2. Delete the existing bank_knowledge collection.
        3. Re-create the collection with vector_size=1024 (bge-m3).
        4. Re-run the full ingestion pipeline on data/raw/.
        5. Print a summary of the rebuild process.
    """
    # TODO: Import and call the rebuild logic
    # from backend.rag.qdrant_manager import delete_collection, create_collection
    # from backend.ingestion.ingest_pipeline import ingest_directory
    # from backend.utils.logger import get_logger

    # logger = get_logger("scripts.rebuild_embeddings")

    # logger.warning("Deleting existing bank_knowledge collection...")
    # delete_collection("bank_knowledge")

    # logger.info("Creating new bank_knowledge collection...")
    # create_collection("bank_knowledge", vector_size=1024)

    # logger.info("Re-ingesting all documents...")
    # raw_data_dir = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "data", "raw"))
    # results = ingest_directory(raw_data_dir, collection_name="bank_knowledge")

    # success = sum(1 for r in results if r["status"] == "success")
    # logger.info("Rebuild complete: %d documents re-indexed", success)

    print("rebuild_embeddings.py — Script skeleton ready. Implementation pending.")


if __name__ == "__main__":
    main()

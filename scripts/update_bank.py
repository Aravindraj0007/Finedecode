# =============================================================================
# FinDecode - Update Bank Documents Script
# =============================================================================
# This script adds or updates documents for a specific bank in the
# Qdrant knowledge base. Use this when new documents are added for
# a particular bank without needing to rebuild the entire collection.
#
# Usage:
#   python scripts/update_bank.py --bank sbi
#   python scripts/update_bank.py --bank hdfc --directory path/to/docs
#
# What it does:
#   1. Accepts a bank name and optional document directory as arguments.
#   2. Scans the specified directory (or data/raw/<bank_name>/) for docs.
#   3. Processes each document through the ingestion pipeline.
#   4. Upserts the new embeddings into the "bank_knowledge" collection.
#
# This is an incremental update — existing vectors for the same bank
# are preserved unless the same chunk IDs are overwritten.
#
# Dependencies:
#   - backend.ingestion.ingest_pipeline  : Document ingestion
#   - backend.utils.logger               : Logging
#   - argparse (standard library)        : Command-line argument parsing
# =============================================================================

import sys
import os

# -------------------------------------------------------------------------
# Add the project root to sys.path so backend modules can be imported.
# -------------------------------------------------------------------------
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


def main():
    """
    Main entry point for the update_bank script.

    Parses command-line arguments and ingests documents for a specific bank.

    TODO: Implement the following steps:
        1. Parse --bank and --directory arguments using argparse.
        2. Determine the source directory for the bank's documents.
        3. Run the ingestion pipeline on the bank's documents.
        4. Print a summary of the update.
    """
    # TODO: Implement argument parsing and bank-specific ingestion
    # import argparse
    # from backend.ingestion.ingest_pipeline import ingest_directory
    # from backend.utils.logger import get_logger

    # logger = get_logger("scripts.update_bank")

    # parser = argparse.ArgumentParser(description="Update bank documents in FinDecode")
    # parser.add_argument("--bank", required=True, help="Bank name (e.g., sbi, hdfc, icici)")
    # parser.add_argument("--directory", default=None, help="Path to documents directory")
    # args = parser.parse_args()

    # bank_name = args.bank.upper()
    # doc_dir = args.directory or os.path.abspath(
    #     os.path.join(os.path.dirname(__file__), "..", "data", "raw", args.bank.lower())
    # )

    # logger.info("Updating documents for bank: %s", bank_name)
    # logger.info("Source directory: %s", doc_dir)

    # results = ingest_directory(doc_dir, collection_name="bank_knowledge")
    # success = sum(1 for r in results if r["status"] == "success")
    # logger.info("Update complete: %d documents processed for %s", success, bank_name)

    print("update_bank.py — Script skeleton ready. Implementation pending.")


if __name__ == "__main__":
    main()

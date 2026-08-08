# =============================================================================
# FinDecode - Ingest All Documents Script
# =============================================================================
# This script runs the full ingestion pipeline on ALL documents found in
# the data/raw/ directory. It processes each supported file (PDF, DOCX,
# TXT) through the pipeline:
#
#   Load → Clean → Generate Metadata → Chunk → Embed → Store in Qdrant
#
# Usage:
#   python scripts/ingest_all.py
#
# What it does:
#   1. Scans the data/raw/ directory for all supported document files.
#   2. Runs the ingestion pipeline on each document.
#   3. Stores the resulting embeddings in the "bank_knowledge" Qdrant
#      collection.
#   4. Prints a summary of processed documents and any errors.
#
# Prerequisites:
#   - Place official bank PDF documents in the data/raw/ directory.
#   - Ensure the virtual environment is activated.
#   - Ensure dependencies are installed (pip install -r requirements.txt).
#
# Dependencies:
#   - backend.ingestion.ingest_pipeline : ingest_directory()
#   - backend.utils.logger              : Logging
# =============================================================================

import sys
import os

# -------------------------------------------------------------------------
# Add the project root to sys.path so backend modules can be imported.
# -------------------------------------------------------------------------
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


def main():
    """
    Main entry point for the ingest_all script.

    Scans data/raw/ for documents and runs the full ingestion pipeline.

    TODO: Implement the following steps:
        1. Import ingest_directory from backend.ingestion.ingest_pipeline.
        2. Define the path to data/raw/.
        3. Call ingest_directory() to process all documents.
        4. Print a summary of results (files processed, chunks created, errors).
    """
    # TODO: Import and call the ingestion pipeline
    # from backend.ingestion.ingest_pipeline import ingest_directory
    # from backend.utils.logger import get_logger

    # logger = get_logger("scripts.ingest_all")

    # raw_data_dir = os.path.join(os.path.dirname(__file__), "..", "data", "raw")
    # raw_data_dir = os.path.abspath(raw_data_dir)

    # logger.info("Starting full ingestion pipeline...")
    # logger.info("Source directory: %s", raw_data_dir)

    # results = ingest_directory(raw_data_dir, collection_name="bank_knowledge")

    # # Print summary
    # success = sum(1 for r in results if r["status"] == "success")
    # errors = sum(1 for r in results if r["status"] == "error")
    # logger.info("Ingestion complete: %d succeeded, %d failed", success, errors)

    print("ingest_all.py — Script skeleton ready. Implementation pending.")


if __name__ == "__main__":
    main()

# =============================================================================
# FinDecode - Ingestion Package Initializer
# =============================================================================
# This file marks the backend/ingestion/ directory as a Python package.
# It contains the document ingestion pipeline modules:
#
#   - pdf_loader.py         : Extract text from text-based PDF files
#   - metadata.py           : Generate metadata for document chunks
#   - dates.py              : Find each document's effective date
#   - chunker.py            : Parent-child chunking strategy
#   - embedder.py           : Generate vector embeddings using BAAI/bge-m3
#   - ingest_pipeline.py    : Orchestrate the full ingestion flow
#
# Ingestion Pipeline Flow:
#   PDF → Extract text (PyPDF)
#   → Parent-Child Chunking → Embed (BAAI/bge-m3) → Store in Qdrant
# =============================================================================

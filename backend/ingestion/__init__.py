# =============================================================================
# FinDecode - Ingestion Package Initializer
# =============================================================================
# This file marks the backend/ingestion/ directory as a Python package.
# It contains the document ingestion pipeline modules:
#
#   - pdf_loader.py         : Extract text from text-based PDF files
#   - structure_parser.py   : Extract text from scanned/complex PDFs and
#                             images using PaddleOCR PP-StructureV3
#   - metadata.py           : Generate metadata for document chunks
#   - chunker.py            : Parent-child chunking strategy
#   - embedder.py           : Generate vector embeddings using BAAI/bge-m3
#   - ingest_pipeline.py    : Orchestrate the full ingestion flow
#
# Ingestion Pipeline Flow:
#   Document → File Type Detection → Extract (PyPDF / PP-StructureV3)
#   → Parent-Child Chunking → Embed (BAAI/bge-m3) → Store in Qdrant
# =============================================================================

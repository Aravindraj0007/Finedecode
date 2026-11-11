# =============================================================================
# FinDecode - Ingestion Pipeline Orchestrator
# =============================================================================
# This module orchestrates the full document ingestion pipeline for a
# single document.  It ties together all ingestion components:
#
#   Step 1 : Load    → Extract text using PyPDFLoader (pdf_loader.py)
#   Step 2 : Chunk   → Create parent-child hierarchy (chunker.py)
#   Step 3 : Validate→ Verify parent-child relationships (chunker.py)
#   Step 4 : Embed   → Generate BAAI/bge-m3 embeddings (embedder.py)
#   Step 5 : Store   → Batch upsert to Qdrant (qdrant_manager.py)
#
# This pipeline processes ONE document at a time.  The batch CLI entry
# point (ingest_bank.py) calls this for each PDF in a source folder.
#
# Dependencies:
#   - backend.ingestion.pdf_loader     : PDF text extraction
#   - backend.ingestion.chunker        : Parent-child chunking + validation
#   - backend.ingestion.embedder       : BAAI/bge-m3 embedding generation
#   - backend.rag.qdrant_manager       : Qdrant storage operations
#   - config                           : All configuration settings
# =============================================================================

import logging
import json
from pathlib import Path

from backend.ingestion.pdf_loader import load_pdf
from backend.ingestion.chunker import (
    ParentChunk,
    ChildChunk,
    create_parent_chunks,
    create_child_chunks,
    validate_parent_child,
)
from backend.ingestion.dates import extract_effective_date
from backend.ingestion.embedder import embed_texts, get_vector_dimension
from backend.guardrails.injection import neutralise_injections
from backend.guardrails.pii import redact_pii
from backend.rag.qdrant_manager import (
    create_collection,
    delete_document_points,
    upsert_vectors,
)
from config import settings

logger = logging.getLogger(__name__)

# Debug artefacts (page text, chunks, payloads) go under <project>/data/,
# independent of the current working directory.
PROJECT_ROOT = Path(__file__).resolve().parents[2]
DATA_DIR = PROJECT_ROOT / "data"


def _write_debug_json(kind: str, institution: str, file_stem: str, data: object) -> None:
    """Write a debug artefact to data/<kind>/<institution>/<file_stem>.json."""
    out_dir = DATA_DIR / kind / institution
    out_dir.mkdir(parents=True, exist_ok=True)
    with open(out_dir / f"{file_stem}.json", "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2, ensure_ascii=False)


def _sanitise_uploaded_pages(pages: list[dict], file_name: str) -> None:
    """Redact PII and neutralise injection phrases in uploaded pages, in place.

    Runs before chunking so neither the vectors nor the stored payload text
    ever contain the original values.  Only counts are logged, never values.
    """
    pii_totals: dict[str, int] = {}
    injections = 0
    for page in pages:
        page["text"], counts = redact_pii(page["text"])
        page["text"], found = neutralise_injections(page["text"])
        injections += found
        for kind, count in counts.items():
            pii_totals[kind] = pii_totals.get(kind, 0) + count
    logger.info(
        "Sanitised upload %s: PII redacted %s, injection spans removed %d",
        file_name, pii_totals, injections,
        extra={"pii_redactions": pii_totals, "injection_spans": injections},
    )
    if injections:
        logger.warning("Upload %s contained %d possible prompt-injection span(s)", file_name, injections)


def ingest_document(
    file_path: str | Path,
    folder_name: str,
    collection_name: str | None = None,
) -> dict:
    """
    Run the full ingestion pipeline on a single PDF document.

    Pipeline steps:
      1. Load PDF pages using PyPDFLoader.
      2. Create parent chunks from the concatenated page text.
      3. Create child chunks FROM each parent's text.
      4. Validate all parent-child relationships.
      5. Embed only child chunks using BAAI/bge-m3.
      6. Upsert child vectors + payloads into Qdrant.

    Args:
        file_path       : Path to the PDF document.
        folder_name     : Name of the parent folder (e.g., "SBI").
        collection_name : Qdrant collection (default: bank_knowledge).

    Returns:
        A summary dictionary:
        {
            "file": str,
            "institution": str,
            "pages_loaded": int,
            "parent_chunks": int,
            "child_chunks": int,
            "vectors_upserted": int,
            "validation_passed": bool,
            "status": "success" | "error",
            "message": str
        }
    """
    file_path = Path(file_path)
    collection_name = collection_name or settings.QDRANT_BANK_COLLECTION
    is_upload = folder_name.strip().lower() == "uploaded"
    # Never copy a user's uploaded document text to disk.
    save_debug_files = not is_upload

    result = {
        "file": file_path.name,
        "institution": "",
        "pages_loaded": 0,
        "parent_chunks": 0,
        "child_chunks": 0,
        "vectors_upserted": 0,
        "validation_passed": False,
        "status": "error",
        "message": "",
    }

    try:
        # -----------------------------------------------------------------
        # Step 1: Load PDF pages
        # -----------------------------------------------------------------
        logger.info("Step 1/5: Loading PDF — %s", file_path.name)
        documents = load_pdf(file_path, folder_name)
        result["pages_loaded"] = len(documents)

        if not documents:
            result["message"] = "No pages extracted from PDF."
            logger.warning("No pages in %s — skipping.", file_path.name)
            return result

        # Extract institution from the first page's metadata
        result["institution"] = documents[0].metadata.get("institution", "UNKNOWN")

        # Convert LangChain Documents to the format chunker expects
        pages = [
            {
                "text": doc.page_content,
                "metadata": doc.metadata,
            }
            for doc in documents
        ]

        # Freshness: one effective date per document, read before any
        # redaction so the original text is used.
        effective_date, date_source = extract_effective_date(
            [p["text"] for p in pages], file_path.name,
        )
        logger.info(
            "Effective date for %s: %s (source: %s)",
            file_path.name, effective_date, date_source,
        )

        if is_upload:
            _sanitise_uploaded_pages(pages, file_path.name)

        if save_debug_files:
            _write_debug_json(
                "processed", result["institution"], file_path.stem,
                [p["text"] for p in pages],
            )

        # -----------------------------------------------------------------
        # Step 2: Create parent chunks
        # -----------------------------------------------------------------
        logger.info("Step 2/5: Creating parent chunks...")
        parent_chunks: list[ParentChunk] = create_parent_chunks(
            pages=pages,
            institution=result["institution"],
            document_name=file_path.name,
        )
        result["parent_chunks"] = len(parent_chunks)

        if not parent_chunks:
            result["message"] = "No parent chunks created (empty text)."
            logger.warning("No parent chunks for %s — skipping.", file_path.name)
            return result

        # -----------------------------------------------------------------
        # Step 3: Create child chunks FROM parent chunks
        # -----------------------------------------------------------------
        logger.info("Step 3/5: Creating child chunks from parents...")
        child_chunks: list[ChildChunk] = create_child_chunks(parent_chunks)
        result["child_chunks"] = len(child_chunks)

        if not child_chunks:
            result["message"] = "No child chunks created."
            logger.warning("No child chunks for %s — skipping.", file_path.name)
            return result
            
        if save_debug_files:
            chunk_data = [
                {
                    "parent_id": c.parent_id,
                    "child_id": c.child_id,
                    "parent_text": c.parent_text,
                    "child_text": c.child_text,
                }
                for c in child_chunks
            ]
            _write_debug_json("chunks", result["institution"], file_path.stem, chunk_data)

        # -----------------------------------------------------------------
        # Step 4: Validate parent-child relationships
        # -----------------------------------------------------------------
        logger.info("Step 4/5: Validating parent-child relationships...")
        validation = validate_parent_child(parent_chunks, child_chunks)
        result["validation_passed"] = validation["is_valid"]

        if not validation["is_valid"]:
            result["message"] = (
                f"Parent-child validation FAILED: "
                f"{validation['invalid_relationships']} invalid relationships. "
                f"Errors: {validation['errors'][:3]}"
            )
            logger.error(
                "STOPPING ingestion for %s — validation failed.",
                file_path.name,
            )
            return result

        # -----------------------------------------------------------------
        # Step 5: Embed child chunks and upsert into Qdrant
        # -----------------------------------------------------------------
        logger.info("Step 5/5: Embedding and upserting %d children...", len(child_chunks))

        # Ensure the collection exists
        vector_dim = get_vector_dimension()
        create_collection(collection_name, vector_size=vector_dim)

        # Prepare child texts for embedding
        child_texts = [c.child_text for c in child_chunks]

        # Embed all child texts in batches
        embeddings = embed_texts(child_texts)

        # Prepare IDs and payloads for Qdrant
        ids = [c.child_id for c in child_chunks]
        payloads = []
        for child in child_chunks:
            # The 12 core fields plus the document-level freshness fields.
            payload = {
                "institution": child.metadata.get("institution"),
                "source_type": child.metadata.get("source_type"),
                "source": child.metadata.get("source"),
                "document_name": child.metadata.get("document_name"),
                "document_type": child.metadata.get("document_type"),
                "category": child.metadata.get("category"),
                "page": child.metadata.get("page"),
                "page_end": child.metadata.get("page_end"),
                "parent_id": child.parent_id,
                "child_id": child.child_id,
                "parent_text": child.parent_text,
                "child_text": child.child_text,
                "effective_date": effective_date,  # ISO yyyy-mm-dd or None
                "date_source": date_source,        # "text" | "filename" | None
            }
            payloads.append(payload)
            
        if save_debug_files:
            _write_debug_json("metadata", result["institution"], file_path.stem, payloads)

        # Remove this document's old chunks first so a changed document
        # doesn't leave stale points behind (IDs depend on chunk position).
        delete_document_points(collection_name, result["institution"], file_path.name)

        # Batch upsert into Qdrant
        upserted = upsert_vectors(
            collection_name=collection_name,
            ids=ids,
            vectors=embeddings,
            payloads=payloads,
        )
        result["vectors_upserted"] = upserted

        # -----------------------------------------------------------------
        # Success
        # -----------------------------------------------------------------
        result["status"] = "success"
        result["message"] = (
            f"Ingested {file_path.name}: {result['pages_loaded']} pages, "
            f"{result['parent_chunks']} parents, {result['child_chunks']} children, "
            f"{upserted} vectors."
        )
        logger.info("✓ %s", result["message"])

    except Exception as e:
        result["status"] = "error"
        result["message"] = f"Error processing {file_path.name}: {str(e)}"
        logger.error("✗ %s", result["message"], exc_info=True)

    return result

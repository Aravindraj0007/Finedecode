"""PDF upload endpoint for the existing uploaded-document retrieval collection."""

from __future__ import annotations

import asyncio
import logging
from pathlib import Path

from fastapi import APIRouter, File, HTTPException, UploadFile
from pydantic import BaseModel

from backend.utils.helpers import generate_doc_id, sanitize_filename
from config import settings

logger = logging.getLogger(__name__)
router = APIRouter()

PDF_MAGIC = b"%PDF-"
PDF_MAGIC_WINDOW = 1024


def _remove_stored_file(path: Path) -> None:
    """Delete an upload that failed to index; never raise from cleanup."""
    try:
        path.unlink(missing_ok=True)
    except OSError:
        # On Windows a timed-out ingestion thread may still hold the file open.
        logger.warning("[upload] could not delete %s after failed indexing", path.name)


class UploadResponse(BaseModel):
    status: str
    filename: str
    document_name: str
    doc_id: str
    message: str
    pages_loaded: int = 0
    chunks_indexed: int = 0


@router.post("/document", response_model=UploadResponse)
async def upload_document(file: UploadFile = File(...)) -> UploadResponse:
    """Store and index a PDF using the project's existing ingestion pipeline.

    PDF is deliberately the only enabled upload format because it is the only
    format implemented by the existing loader; unsupported formats return a
    clear 422 rather than appearing to upload successfully and being unusable.
    """
    original_name = Path(file.filename or "document.pdf").name
    if Path(original_name).suffix.lower() != ".pdf":
        raise HTTPException(status_code=422, detail="Only PDF uploads are currently supported.")

    # Size and content are checked in memory, before anything touches disk.
    maximum_bytes = settings.MAX_UPLOAD_SIZE_MB * 1024 * 1024
    content = await file.read(maximum_bytes + 1)
    if not content:
        raise HTTPException(status_code=422, detail="The uploaded file is empty.")
    if len(content) > maximum_bytes:
        raise HTTPException(status_code=413, detail=f"Upload exceeds the {settings.MAX_UPLOAD_SIZE_MB} MB limit.")
    # PDF readers accept the "%PDF-" header anywhere in the first 1 KB.
    if PDF_MAGIC not in content[:PDF_MAGIC_WINDOW]:
        logger.warning("[upload] rejected %r: missing PDF header", original_name)
        raise HTTPException(status_code=422, detail="The uploaded file is not a valid PDF.")

    from backend.ingestion.ingest_pipeline import ingest_document

    doc_id = generate_doc_id()
    stored_name = f"{doc_id}_{sanitize_filename(original_name)}"
    upload_dir = Path(settings.UPLOAD_DIR)
    upload_dir.mkdir(parents=True, exist_ok=True)
    destination = upload_dir / stored_name
    destination.write_bytes(content)

    try:
        logger.info("[upload] indexing %s into %s", stored_name, settings.QDRANT_UPLOADED_COLLECTION)
        result = await asyncio.wait_for(
            asyncio.to_thread(
                ingest_document,
                file_path=destination,
                folder_name="uploaded",
                collection_name=settings.QDRANT_UPLOADED_COLLECTION,
            ),
            timeout=settings.PIPELINE_TIMEOUT_SECONDS,
        )
    except asyncio.TimeoutError as exc:
        logger.error("[upload] indexing timed out for %s", stored_name)
        _remove_stored_file(destination)
        raise HTTPException(status_code=504, detail="Document indexing timed out. Please try a smaller PDF.") from exc
    except Exception as exc:
        logger.exception("[upload] indexing failed for %s", stored_name)
        _remove_stored_file(destination)
        raise HTTPException(status_code=503, detail="Document indexing failed. Please try again.") from exc

    if result.get("status") != "success":
        logger.error("[upload] ingestion failed for %s: %s", stored_name, result.get("message"))
        _remove_stored_file(destination)
        raise HTTPException(
            status_code=422,
            detail="The document could not be indexed. Please check that it is a readable, text-based PDF.",
        )

    return UploadResponse(
        status="success",
        filename=original_name,
        document_name=stored_name,
        doc_id=doc_id,
        message="Document indexed. Your next question will be scoped to this PDF.",
        pages_loaded=result.get("pages_loaded", 0),
        chunks_indexed=result.get("vectors_upserted", 0),
    )

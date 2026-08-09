"""PDF upload endpoint for the existing uploaded-document retrieval collection."""

from __future__ import annotations

import asyncio
import logging
from pathlib import Path

from fastapi import APIRouter, File, HTTPException, UploadFile
from pydantic import BaseModel

from backend.utils.helpers import generate_doc_id
from config import settings

logger = logging.getLogger(__name__)
router = APIRouter()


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

    maximum_bytes = settings.MAX_UPLOAD_SIZE_MB * 1024 * 1024
    content = await file.read(maximum_bytes + 1)
    if not content:
        raise HTTPException(status_code=422, detail="The uploaded file is empty.")
    if len(content) > maximum_bytes:
        raise HTTPException(status_code=413, detail=f"Upload exceeds the {settings.MAX_UPLOAD_SIZE_MB} MB limit.")

    doc_id = generate_doc_id()
    stored_name = f"{doc_id}_{original_name}"
    upload_dir = Path(settings.UPLOAD_DIR)
    upload_dir.mkdir(parents=True, exist_ok=True)
    destination = upload_dir / stored_name
    destination.write_bytes(content)

    from backend.ingestion.ingest_pipeline import ingest_document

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
        raise HTTPException(status_code=504, detail="Document indexing timed out. Please try a smaller PDF.") from exc
    except Exception as exc:
        logger.exception("[upload] indexing failed for %s", stored_name)
        raise HTTPException(status_code=503, detail="Document indexing failed. Please try again.") from exc

    if result.get("status") != "success":
        logger.error("[upload] ingestion failed: %s", result.get("message"))
        raise HTTPException(status_code=422, detail=result.get("message", "Document could not be indexed."))

    return UploadResponse(
        status="success",
        filename=original_name,
        document_name=stored_name,
        doc_id=doc_id,
        message="Document indexed. Your next question will be scoped to this PDF.",
        pages_loaded=result.get("pages_loaded", 0),
        chunks_indexed=result.get("vectors_upserted", 0),
    )

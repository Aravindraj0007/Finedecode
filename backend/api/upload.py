"""PDF upload endpoints for the uploaded-document retrieval collection.

POST   /api/upload/document                  store + index a PDF
DELETE /api/upload/document/{document_name}  remove its file and vectors

Uploads are temporary: cleanup_old_uploads() runs at startup and removes
files (and their vectors) older than UPLOAD_RETENTION_HOURS.
"""

from __future__ import annotations

import asyncio
import logging
import threading
import time
from pathlib import Path

from fastapi import APIRouter, File, HTTPException, UploadFile
from pydantic import BaseModel

from backend.utils.helpers import UPLOAD_NAME_PATTERN, generate_doc_id, sanitize_filename
from config import settings

logger = logging.getLogger(__name__)
router = APIRouter()

PDF_MAGIC = b"%PDF-"
PDF_MAGIC_WINDOW = 1024
# A multipart body is a little larger than the file inside it (boundaries,
# headers), so the early Content-Length check allows this much on top.
MULTIPART_OVERHEAD_BYTES = 64 * 1024

UNREADABLE_DETAIL = (
    "I couldn't read any text in this PDF. If it is a scanned copy or a photo, I can't read it yet. "
    "Try the PDF your bank emailed you or the one downloaded from net banking."
)
TIMEOUT_DETAIL = "This PDF is taking too long to read. Try a smaller file, or only the pages you need."


def too_large_detail() -> str:
    return f"Upload exceeds the {settings.MAX_UPLOAD_SIZE_MB} MB limit."


def content_length_too_large(content_length: str | None) -> bool:
    """True when a request's Content-Length header alone proves the upload is too big.

    Used by a middleware in main.py so an oversized body is refused before
    it is read. Requests without the header are still checked after reading.
    """
    if not content_length or not content_length.isdigit():
        return False
    return int(content_length) > settings.MAX_UPLOAD_SIZE_MB * 1024 * 1024 + MULTIPART_OVERHEAD_BYTES


def _remove_stored_file(path: Path) -> None:
    """Delete a stored upload; never raise from cleanup."""
    try:
        path.unlink(missing_ok=True)
    except OSError:
        # On Windows a timed-out ingestion thread may still hold the file open.
        logger.warning("[upload] could not delete %s", path.name)


def discard_upload(document_name: str) -> None:
    """Delete an uploaded document's vectors and its stored file."""
    from backend.retrieval.qdrant_store import delete_document_points

    delete_document_points(settings.QDRANT_UPLOADED_COLLECTION, None, document_name)
    _remove_stored_file(Path(settings.UPLOAD_DIR) / document_name)
    logger.info("[upload] discarded %s", document_name)


def cleanup_old_uploads(max_age_hours: float | None = None) -> int:
    """Discard stored uploads older than the retention period; return how many."""
    hours = settings.UPLOAD_RETENTION_HOURS if max_age_hours is None else max_age_hours
    upload_dir = Path(settings.UPLOAD_DIR)
    if not upload_dir.is_dir():
        return 0
    cutoff = time.time() - hours * 3600
    removed = 0
    for path in upload_dir.iterdir():
        # Only touch files this API stored (uuid-prefixed names).
        if path.is_file() and UPLOAD_NAME_PATTERN.fullmatch(path.name) and path.stat().st_mtime < cutoff:
            discard_upload(path.name)
            removed += 1
    if removed:
        logger.info("[upload] removed %d uploads older than %s hours", removed, hours)
    return removed


class _IngestJob:
    """State shared by an upload request and its ingestion thread.

    asyncio.wait_for cannot stop a thread, so after a timeout the thread keeps
    going and may still write vectors. Whichever side finishes second cleans
    up: the thread if the request already gave up, or the request if the
    thread had already finished. The lock makes that decision race-free.
    """

    def __init__(self) -> None:
        self.lock = threading.Lock()
        self.abandoned = False  # the request timed out
        self.finished = False   # the thread has returned


def _ingest_in_worker(job: _IngestJob, destination: Path) -> dict:
    from backend.ingestion.ingest_pipeline import ingest_document

    try:
        return ingest_document(
            file_path=destination,
            folder_name="uploaded",
            collection_name=settings.QDRANT_UPLOADED_COLLECTION,
        )
    finally:
        with job.lock:
            job.finished = True
            abandoned = job.abandoned
        if abandoned:
            logger.warning("[upload] indexing of %s finished after the timeout; discarding it", destination.name)
            discard_upload(destination.name)


class UploadResponse(BaseModel):
    status: str
    filename: str
    document_name: str
    doc_id: str
    message: str
    pages_loaded: int = 0
    chunks_indexed: int = 0


class DeleteResponse(BaseModel):
    status: str
    document_name: str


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
        raise HTTPException(status_code=413, detail=too_large_detail())
    # PDF readers accept the "%PDF-" header anywhere in the first 1 KB.
    if PDF_MAGIC not in content[:PDF_MAGIC_WINDOW]:
        logger.warning("[upload] rejected an upload: missing PDF header")
        raise HTTPException(status_code=422, detail="The uploaded file is not a valid PDF.")

    doc_id = generate_doc_id()
    stored_name = f"{doc_id}_{sanitize_filename(original_name)}"
    upload_dir = Path(settings.UPLOAD_DIR)
    upload_dir.mkdir(parents=True, exist_ok=True)
    destination = upload_dir / stored_name
    destination.write_bytes(content)

    job = _IngestJob()
    try:
        logger.info("[upload] indexing %s into %s", stored_name, settings.QDRANT_UPLOADED_COLLECTION)
        result = await asyncio.wait_for(
            asyncio.to_thread(_ingest_in_worker, job, destination),
            timeout=settings.PIPELINE_TIMEOUT_SECONDS,
        )
    except asyncio.TimeoutError as exc:
        logger.error("[upload] indexing timed out for %s", stored_name)
        with job.lock:
            job.abandoned = True
            finished = job.finished
        if finished:
            # The thread finished just as we gave up, so it will not clean up.
            await asyncio.to_thread(discard_upload, stored_name)
        else:
            _remove_stored_file(destination)
        raise HTTPException(status_code=504, detail=TIMEOUT_DETAIL) from exc
    except Exception as exc:
        logger.exception("[upload] indexing failed for %s", stored_name)
        _remove_stored_file(destination)
        raise HTTPException(status_code=503, detail="Document indexing failed. Please try again.") from exc

    if result.get("status") != "success":
        logger.error("[upload] ingestion failed for %s: %s", stored_name, result.get("message"))
        _remove_stored_file(destination)
        raise HTTPException(status_code=422, detail=UNREADABLE_DETAIL)

    return UploadResponse(
        status="success",
        filename=original_name,
        document_name=stored_name,
        doc_id=doc_id,
        message="Document indexed. Your next question will be scoped to this PDF.",
        pages_loaded=result.get("pages_loaded", 0),
        chunks_indexed=result.get("vectors_upserted", 0),
    )


@router.delete("/document/{document_name}", response_model=DeleteResponse)
async def delete_document(document_name: str) -> DeleteResponse:
    """Delete an uploaded PDF's vectors and stored file."""
    # The pattern (uuid prefix + sanitised name) rules out path separators
    # and anything this API did not create.
    if not UPLOAD_NAME_PATTERN.fullmatch(document_name):
        raise HTTPException(status_code=422, detail="Invalid document name.")
    if not (Path(settings.UPLOAD_DIR) / document_name).is_file():
        raise HTTPException(status_code=404, detail="Document not found.")
    try:
        await asyncio.to_thread(discard_upload, document_name)
    except Exception as exc:
        logger.exception("[upload] delete failed for %s", document_name)
        raise HTTPException(status_code=503, detail="The document could not be deleted. Please try again.") from exc
    return DeleteResponse(status="deleted", document_name=document_name)

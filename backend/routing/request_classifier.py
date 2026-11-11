# =============================================================================
# FinDecode - Rule-Based Request Classifier
# =============================================================================
# Deterministic routing: decides which Qdrant collection a chat request
# searches. No LLM involved.
#
# Rules:
#   1. A document_name (an already-uploaded file) or an attached file
#        -> "query_with_document", collection "uploaded_documents".
#   2. Otherwise
#        -> "query_only", collection "bank_knowledge".
#
# Note: uploads are parsed and indexed by the upload endpoint, not here.
# Institution filtering (which bank a question is about) is done by the
# Retrieval Agent, not by this classifier.
#
# Status: at the time of writing, backend/api/chat.py calls
# classify_request(query=...) and then overrides the route itself when a
# document_name is present. Passing document_name here gives the same
# result. Phase 3 is expected to replace this module with agent routing.
#
# Dependencies:
#   - None (pure Python logic)
# =============================================================================


from pathlib import Path
from typing import Optional

from config import settings

# ---------------------------------------------------------------------------
# Request type constants
# ---------------------------------------------------------------------------
QUERY_ONLY = "query_only"
QUERY_WITH_DOCUMENT = "query_with_document"


# ---------------------------------------------------------------------------
# Supported file extensions for document upload
# ---------------------------------------------------------------------------
SUPPORTED_FILE_EXTENSIONS = {".pdf", ".docx", ".png", ".jpg", ".jpeg", ".txt"}


def classify_request(
    query: Optional[str] = None,
    file=None,
    document_name: Optional[str] = None,
) -> dict:
    """
    Classify an incoming request and determine the routing path.

    Args:
        query         : The user's text query (may be None or empty).
        file          : An attached file object with a 'filename' attribute
                        (None if no file was attached).
        document_name : Name of a previously uploaded document the question
                        is about (None for general banking questions).

    Returns:
        A dictionary containing:
            - "request_type" (str)  : QUERY_ONLY or QUERY_WITH_DOCUMENT
            - "query" (str)         : The user's cleaned query text
            - "has_file" (bool)     : Whether a file or document_name was given
            - "file_type" (str)     : Detected file extension (or None)
            - "collection" (str)    : Target Qdrant collection name
            - "processing_path" (str): Description of the processing route

    Raises:
        ValueError: If neither query nor file is provided.

    Example:
        >>> classify_request(query="What are SBI savings rates?")
        {
            "request_type": "query_only",
            "query": "What are SBI savings rates?",
            "has_file": False,
            "file_type": None,
            "collection": settings.QDRANT_BANK_COLLECTION,
            "processing_path": "bank_knowledge_retrieval"
        }

        >>> classify_request(query="Summarize this document", file=uploaded_file)
        {
            "request_type": "query_with_document",
            "query": "Summarize this document",
            "has_file": True,
            "file_type": ".pdf",
            "collection": settings.QDRANT_UPLOADED_COLLECTION,
            "processing_path": "document_specific_retrieval"
        }

        >>> classify_request(query="Any hidden fees?", document_name="letter.pdf")["request_type"]
        "query_with_document"
    """
    cleaned_query = (query or "").strip()
    if not cleaned_query and file is None and not document_name:
        raise ValueError("Provide a query or an uploaded document.")

    if file is None and not document_name:
        return {
            "request_type": QUERY_ONLY,
            "query": cleaned_query,
            "has_file": False,
            "file_type": None,
            "collection": settings.QDRANT_BANK_COLLECTION,
            "processing_path": "bank_knowledge_retrieval",
        }

    if file is not None:
        file_type = detect_file_type(getattr(file, "filename", ""))
    else:
        # The stored document was validated when it was uploaded.
        file_type = Path(document_name).suffix.lower() or None
    return {
        "request_type": QUERY_WITH_DOCUMENT,
        "query": cleaned_query,
        "has_file": True,
        "file_type": file_type,
        "collection": settings.QDRANT_UPLOADED_COLLECTION,
        "processing_path": "document_specific_retrieval",
    }


def detect_file_type(filename: str) -> str:
    """
    Detect the file type from the filename extension.

    Args:
        filename: Name of the uploaded file (e.g., "document.pdf").

    Returns:
        The lowercase file extension including the dot (e.g., ".pdf").

    Raises:
        ValueError: If the file extension is not in SUPPORTED_FILE_EXTENSIONS.
    """
    extension = Path(filename or "").suffix.lower()
    if extension not in SUPPORTED_FILE_EXTENSIONS:
        supported = ", ".join(sorted(SUPPORTED_FILE_EXTENSIONS))
        raise ValueError(f"Unsupported file type. Supported types: {supported}.")
    return extension

# =============================================================================
# FinDecode - Rule-Based Request Classifier
# =============================================================================
# This module implements a deterministic, rule-based request classifier
# that replaces the LLM-powered Supervisor Agent. It routes incoming
# requests based on simple, reliable rules.
#
# Classification Logic:
#   The classifier examines whether the request contains:
#     1. A user query ONLY          → Route to bank knowledge retrieval
#     2. A user query + uploaded file → Route to document-specific retrieval
#
# Routing Paths:
#
#   Path 1: Query Only (General Banking)
#     - User submits a text query without any file attachment.
#     - The system searches the permanent "bank_knowledge" Qdrant collection.
#     - The Retrieval Agent applies metadata filters and performs
#       parent-child retrieval against pre-indexed bank documents.
#
#   Path 2: Query + Uploaded Document
#     - User submits a text query WITH a file attachment (PDF, DOCX, etc.).
#     - File type is detected and the document is processed using the
#       appropriate parser (PyPDFLoader for text PDFs, PP-StructureV3
#       for scanned/complex documents, native parser for text files).
#     - The processed content is made available for document-specific
#       retrieval via the "uploaded_documents" Qdrant collection.
#
# Why Rule-Based Instead of LLM-Based?
#   - Deterministic : Same input always produces the same routing decision.
#   - Fast          : No LLM inference latency for classification.
#   - Cost-effective: No LLM tokens consumed for routing.
#   - Reliable      : Simple logic with clear, testable conditions.
#
# Dependencies:
#   - None (pure Python logic — no external libraries needed)
# =============================================================================


# ---------------------------------------------------------------------------
# Request type constants
# ---------------------------------------------------------------------------
QUERY_ONLY = "query_only"
QUERY_WITH_DOCUMENT = "query_with_document"


# ---------------------------------------------------------------------------
# Supported file extensions for document upload
# ---------------------------------------------------------------------------
SUPPORTED_FILE_EXTENSIONS = {".pdf", ".docx", ".png", ".jpg", ".jpeg", ".txt"}


def classify_request(query: str = None, file=None) -> dict:
    """
    Classify an incoming request and determine the routing path.

    This function examines the presence of a query and/or an uploaded
    file to determine how the request should be processed.

    Args:
        query : The user's text query (may be None or empty).
        file  : The uploaded file object (None if no file was uploaded).
                Expected to have a 'filename' attribute for type detection.

    Returns:
        A dictionary containing:
            - "request_type" (str)  : QUERY_ONLY or QUERY_WITH_DOCUMENT
            - "query" (str)         : The user's cleaned query text
            - "has_file" (bool)     : Whether a file was attached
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
            "collection": "bank_knowledge",
            "processing_path": "bank_knowledge_retrieval"
        }

        >>> classify_request(query="Summarize this document", file=uploaded_file)
        {
            "request_type": "query_with_document",
            "query": "Summarize this document",
            "has_file": True,
            "file_type": ".pdf",
            "collection": "uploaded_documents",
            "processing_path": "document_specific_retrieval"
        }
    """
    cleaned_query = (query or "").strip()
    if not cleaned_query and file is None:
        raise ValueError("Provide a query or an uploaded document.")

    if file is None:
        return {
            "request_type": QUERY_ONLY,
            "query": cleaned_query,
            "has_file": False,
            "file_type": None,
            "collection": "bank_knowledge",
            "processing_path": "bank_knowledge_retrieval",
        }

    file_type = detect_file_type(getattr(file, "filename", ""))
    return {
        "request_type": QUERY_WITH_DOCUMENT,
        "query": cleaned_query,
        "has_file": True,
        "file_type": file_type,
        "collection": "uploaded_documents",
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
    from pathlib import Path

    extension = Path(filename or "").suffix.lower()
    if extension not in SUPPORTED_FILE_EXTENSIONS:
        supported = ", ".join(sorted(SUPPORTED_FILE_EXTENSIONS))
        raise ValueError(f"Unsupported file type. Supported types: {supported}.")
    return extension

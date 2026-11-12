# =============================================================================
# FinDecode - PDF Loader
# =============================================================================
# This module handles text extraction from PDF documents using LangChain's
# PyPDFLoader.  It is the primary loader for text-based (non-scanned) PDFs.
#
# What this module does:
#   1. Takes a PDF file path and the parent folder name.
#   2. Loads every page using PyPDFLoader (page-by-page extraction).
#   3. Attaches FinDecode metadata to each page (institution, bank,
#      source_type, document_name, page, file_type).
#   4. Returns a list of LangChain Document objects ready for chunking.
#
# What this module does NOT do:
#   - OCR: scanned or photographed PDFs have no text layer and yield no
#     text, so they cannot be indexed.
#   - Any format other than PDF.
#
# Dependencies:
#   - langchain_community.document_loaders : PyPDFLoader
#   - backend.ingestion.metadata           : generate_document_metadata
# =============================================================================

import logging
import re
from pathlib import Path

from langchain_community.document_loaders import PyPDFLoader
from langchain_core.documents import Document


def clean_rupee_symbol(text: str) -> str:
    """Replace the mis-encoded rupee symbols that PDF extraction produces with '₹'."""
    if not text:
        return text
    # Trade-off: we only rewrite characters that are almost never real text
    # before a number. The old "A<digit>" rule also caught genuine text like
    # "Annexure A1" or "Form A2", so it was dropped; PDFs that encode the rupee
    # as "A" will keep the "A" rather than risk corrupting other text.
    text = re.sub(r"`(?=\d)", "₹", text)           # '`25,000' -> '₹25,000'
    text = re.sub(r"�(?=\d)", "₹", text)      # Unicode replacement character
    text = re.sub(r"(?<!\S)\?(?=\d)", "₹", text)   # ' ?125' -> ' ₹125', but not 'Q?1'
    return text


from backend.ingestion.metadata import generate_document_metadata

logger = logging.getLogger(__name__)


def load_pdf(file_path: str | Path, folder_name: str) -> list[Document]:
    """
    Extract text from a PDF file, page by page, using PyPDFLoader.

    Each page is returned as a LangChain Document with both the original
    PyPDFLoader metadata and the FinDecode metadata merged together.

    Args:
        file_path   : Absolute or relative path to the PDF file.
        folder_name : Name of the parent folder (e.g., "SBI", "axis bank").
                      Used to derive institution and source_type.

    Returns:
        A list of LangChain Document objects, one per page, each containing:
            - page_content (str) : The extracted text of the page.
            - metadata (dict)    : Merged PyPDFLoader + FinDecode metadata.

    Raises:
        FileNotFoundError: If the PDF file does not exist.
        Exception: Any error from PyPDFLoader is propagated with logging.

    Example:
        >>> docs = load_pdf("data/raw/SBI/SBI_charges.pdf", "SBI")
        >>> docs[0].metadata["institution"]
        'SBI'
        >>> docs[0].metadata["page"]
        0
    """
    file_path = Path(file_path)

    # -------------------------------------------------------------------------
    # Validate the file exists before attempting to load
    # -------------------------------------------------------------------------
    if not file_path.exists():
        raise FileNotFoundError(f"PDF file not found: {file_path}")

    logger.info("Loading PDF: %s", file_path.name)

    # -------------------------------------------------------------------------
    # Use PyPDFLoader to extract text page-by-page
    # -------------------------------------------------------------------------
    loader = PyPDFLoader(str(file_path))
    raw_pages: list[Document] = loader.load()

    # -------------------------------------------------------------------------
    # Enrich each page with FinDecode metadata
    # -------------------------------------------------------------------------
    documents: list[Document] = []

    for page_doc in raw_pages:
        # PyPDFLoader provides {"source": "...", "page": N} in metadata
        page_number = page_doc.metadata.get("page", 0)

        # Generate the full FinDecode metadata for this page
        findecode_metadata = generate_document_metadata(
            file_path=file_path,
            folder_name=folder_name,
            page=page_number,
        )

        # Merge: FinDecode metadata takes priority over PyPDFLoader defaults
        merged_metadata = {**page_doc.metadata, **findecode_metadata}

        # Create a new Document with the merged metadata and cleaned text
        cleaned_text = clean_rupee_symbol(page_doc.page_content)
        enriched_doc = Document(
            page_content=cleaned_text,
            metadata=merged_metadata,
        )
        documents.append(enriched_doc)

    logger.info(
        "Loaded %d pages from %s (institution=%s)",
        len(documents),
        file_path.name,
        documents[0].metadata.get("institution", "UNKNOWN") if documents else "N/A",
    )

    return documents


def discover_pdfs(folder_path: str | Path) -> list[Path]:
    """
    Discover all PDF files in a given folder recursively.

    Args:
        folder_path: Path to the folder to scan for PDFs.

    Returns:
        A sorted list of Path objects for every .pdf file found.

    Raises:
        FileNotFoundError: If the folder does not exist.
    """
    folder_path = Path(folder_path)

    if not folder_path.is_dir():
        raise FileNotFoundError(f"Folder not found: {folder_path}")

    # Collect all .pdf files recursively (case-insensitive on Windows)
    pdf_files = sorted(folder_path.rglob("*.pdf"))

    logger.info(
        "Discovered %d PDF files in %s",
        len(pdf_files),
        folder_path.name,
    )

    return pdf_files

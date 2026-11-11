# =============================================================================
# FinDecode - Metadata Generator
# =============================================================================
# This module generates structured metadata for each document and its
# chunks. Metadata is attached to vector embeddings stored in Qdrant
# and used for filtering during retrieval.
#
# Key Design Decisions:
#   - Institution name is derived automatically from the parent folder
#     name using the FOLDER_TO_INSTITUTION mapping in config.py.
#   - RBI is classified as source_type="regulator" (not a bank).
#   - All other institutions are classified as source_type="bank".
#   - Category detection is optional and never blocks ingestion.
#   - No LLM is used for classification at this stage.
#
# Required Metadata Fields:
#   - institution   : Canonical short code (e.g., "SBI", "AXIS", "RBI")
#   - source_type   : "bank" or "regulator"
#   - source        : "official"
#   - document_name : Filename of the source PDF
#   - document_type : "pdf"
#   - category      : Detected category or "Unknown"
#   - page          : Page number (0-indexed, from PyPDFLoader)
#
# Dependencies:
#   - pathlib            : Path manipulation
#   - config             : FOLDER_TO_INSTITUTION, REGULATOR_SOURCES
# =============================================================================

import logging
import re
from pathlib import Path

from config import FOLDER_TO_INSTITUTION, REGULATOR_SOURCES

logger = logging.getLogger(__name__)


def get_institution_from_folder(folder_name: str) -> str:
    """
    Map a raw folder name to its canonical institution short code.

    The mapping is defined in config.FOLDER_TO_INSTITUTION.
    If the folder name is not in the mapping, it is uppercased as-is.

    Args:
        folder_name: The name of the folder (e.g., "axis bank", "SBI").

    Returns:
        The canonical institution code (e.g., "AXIS", "SBI").

    Examples:
        >>> get_institution_from_folder("axis bank")
        'AXIS'
        >>> get_institution_from_folder("SBI")
        'SBI'
        >>> get_institution_from_folder("rbi")
        'RBI'
    """
    # Normalize to lowercase for consistent lookup
    key = folder_name.strip().lower()
    institution = FOLDER_TO_INSTITUTION.get(key, folder_name.upper())
    return institution


def get_source_type(institution: str) -> str:
    """
    Determine the source type for a given institution.

    RBI (and any institution listed in REGULATOR_SOURCES) is classified
    as "regulator". All other institutions are classified as "bank".

    Args:
        institution: The canonical institution code (e.g., "SBI", "RBI").

    Returns:
        "bank" or "regulator".

    Examples:
        >>> get_source_type("SBI")
        'bank'
        >>> get_source_type("RBI")
        'regulator'
    """
    if institution.upper() in REGULATOR_SOURCES:
        return "regulator"
    return "bank"


def generate_document_metadata(
    file_path: Path,
    folder_name: str,
    page: int = 0,
) -> dict:
    """
    Generate the complete metadata dictionary for a single document page.

    This metadata is attached to every chunk derived from this page and
    is stored as the Qdrant point payload for filtered retrieval.

    Args:
        file_path   : Full path to the source document.
        folder_name : Name of the parent folder (e.g., "SBI", "axis bank").
        page        : Page number (0-indexed, from PyPDFLoader).

    Returns:
        A dictionary containing all required metadata fields:
        {
            "institution": "SBI",
            "source_type": "bank",
            "source": "official",
            "document_name": "filename.pdf",
            "document_type": "pdf",
            "category": "Savings Account",
            "page": 0
        }
    """
    # Derive institution and source type from the folder name
    institution = get_institution_from_folder(folder_name)
    source_type = get_source_type(institution)
    
    # Extract filename
    file_path = Path(file_path)
    document_name = file_path.name

    # For regulators, we still keep source="official" and institution="RBI"
    # Detect category from filename
    category = detect_category_from_filename(document_name) or "Unknown"

    metadata = {
        "institution": institution,
        "source_type": source_type,
        "source": "official",
        "document_name": document_name,
        "document_type": "pdf",
        "category": category,
        "page": page,
    }

    return metadata


def detect_category_from_filename(filename: str) -> str:
    """
    Attempt to detect a document category from its filename.

    This is a best-effort heuristic based on common banking keywords.
    Keywords are matched as whole words of the filename.

    IMPORTANT: Category detection must NEVER block or stop ingestion.

    Args:
        filename: The document filename (e.g., "SBI_savings_charges.pdf").

    Returns:
        A category string (e.g., "Savings Account", "Loan", "KYC")
        or "Unknown" if no category is detected.
    """
    # Split the name into lowercase words on any non-alphanumeric character
    # ("Corp-Corporate_Card.pdf" -> " corp corporate card "), so keywords
    # only match whole words: "rd" no longer matches inside "ca-rd".
    words = re.split(r"[^a-z0-9]+", Path(filename).stem.lower())
    padded = " " + " ".join(w for w in words if w) + " "

    # Keyword-to-category mapping (order matters — first match wins).
    # Card categories come before short abbreviations like "fd" and "rd".
    keyword_categories = [
        (["credit card", "corporate card"], "Credit Card"),
        (["atm", "debit card"], "ATM/Debit Card"),
        (["savings", "saving"], "Savings Account"),
        (["current account"], "Current Account"),
        (["fixed deposit", "fd", "fds", "term deposit"], "Fixed Deposit"),
        (["recurring deposit", "rd"], "Recurring Deposit"),
        (["home loan", "housing"], "Home Loan"),
        (["car loan", "vehicle", "auto loan"], "Car Loan"),
        (["personal loan"], "Personal Loan"),
        (["education loan", "student"], "Education Loan"),
        (["kyc", "know your customer"], "KYC"),
        (["nri", "non resident"], "NRI Services"),
        (["locker", "safe deposit", "safe custody"], "Locker"),
        (["service charge", "service charges", "charges", "fee", "fees", "penal"], "Service Charges"),
        (["circular", "circulars", "notice", "advisory"], "Circular/Notice"),
        (["regulation", "regulations"], "Regulations"),
        (["insurance"], "Insurance"),
        (["yono", "mobile banking", "internet banking"], "Digital Banking"),
    ]

    for keywords, category in keyword_categories:
        for keyword in keywords:
            if f" {keyword} " in padded:
                return category

    return "Unknown"

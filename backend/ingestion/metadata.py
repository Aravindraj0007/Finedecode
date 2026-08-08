# =============================================================================
# FinDecode - Metadata Generator
# =============================================================================
# This module generates structured metadata for each document and its
# chunks. Metadata is attached to vector embeddings stored in Qdrant
# and used for filtering during retrieval.
#
# Metadata Fields:
#   - bank_name (str)      : Name of the bank (e.g., "SBI", "HDFC", "ICICI")
#   - document_type (str)  : Type of document (e.g., "circular", "policy",
#                            "terms_and_conditions", "fee_schedule")
#   - document_title (str) : Title or name of the source document
#   - source_file (str)    : Original filename of the source document
#   - page_number (int)    : Page number within the source document
#   - chunk_index (int)    : Index of the chunk within the document
#   - date_published (str) : Publication date of the document (if available)
#   - language (str)       : Language of the content (e.g., "en", "hi")
#   - upload_type (str)    : "pre_indexed" or "user_uploaded"
#
# Usage:
#   Metadata enables filtered retrieval — for example, searching only
#   SBI documents or only fee schedules across all banks.
#
# Dependencies:
#   - os, re (standard library)
# =============================================================================


# ---------------------------------------------------------------------------
# TODO: Implement metadata extraction from filename and content
# ---------------------------------------------------------------------------
# def generate_metadata(
#     file_path: str,
#     page_number: int = 0,
#     chunk_index: int = 0,
#     upload_type: str = "pre_indexed"
# ) -> dict:
#     """
#     Generate metadata dictionary for a document chunk.
#
#     Args:
#         file_path    : Path to the original source document.
#         page_number  : Page number of the chunk (1-indexed, 0 if N/A).
#         chunk_index  : Index of the chunk within the document.
#         upload_type  : "pre_indexed" (bank docs) or "user_uploaded".
#
#     Returns:
#         A dictionary containing all metadata fields for the chunk.
#     """
#     pass
# ---------------------------------------------------------------------------


# ---------------------------------------------------------------------------
# TODO: Implement bank name extraction from filename
# ---------------------------------------------------------------------------
# def extract_bank_name(file_path: str) -> str:
#     """
#     Infer the bank name from the document filename.
#
#     Expected naming convention: <bank_name>_<document_type>_<rest>.pdf
#     Example: "sbi_savings_account_charges_2024.pdf" → "SBI"
#     """
#     pass
# ---------------------------------------------------------------------------


# ---------------------------------------------------------------------------
# TODO: Implement document type classification
# ---------------------------------------------------------------------------
# def classify_document_type(file_path: str, content: str = "") -> str:
#     """
#     Classify the type of banking document based on filename and content.
#
#     Returns one of: "circular", "policy", "terms_and_conditions",
#                     "fee_schedule", "loan_document", "kyc_policy",
#                     "general", "unknown"
#     """
#     pass
# ---------------------------------------------------------------------------

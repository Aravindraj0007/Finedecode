# =============================================================================
# FinDecode - General-Purpose Helpers
# =============================================================================
# This module provides general-purpose utility functions used across
# the FinDecode backend. These are small, reusable functions that don't
# belong to a specific domain module.
#
# Functions:
#   - File type detection and validation
#   - Text truncation and formatting
#   - Unique ID generation
#   - File size formatting
#
# Dependencies:
#   - os, uuid, mimetypes (standard library)
# =============================================================================

import os
import uuid


# ---------------------------------------------------------------------------
# Supported File Extensions
# ---------------------------------------------------------------------------
# These are the file types that FinDecode can process for document Q&A.
# ---------------------------------------------------------------------------
SUPPORTED_EXTENSIONS = {".pdf", ".docx", ".png", ".jpg", ".jpeg", ".txt"}


def is_supported_file(filename: str) -> bool:
    """
    Check if a file has a supported extension for processing.

    Args:
        filename: Name or path of the file to check.

    Returns:
        True if the file extension is in SUPPORTED_EXTENSIONS, False otherwise.
    """
    ext = os.path.splitext(filename)[1].lower()
    return ext in SUPPORTED_EXTENSIONS


def get_file_extension(filename: str) -> str:
    """
    Extract the lowercase file extension from a filename.

    Args:
        filename: Name or path of the file.

    Returns:
        The file extension including the dot (e.g., ".pdf").
    """
    return os.path.splitext(filename)[1].lower()


def generate_doc_id() -> str:
    """
    Generate a unique document identifier.

    Used to track uploaded documents through the ingestion pipeline
    and link them to their Qdrant collection entries.

    Returns:
        A UUID4 string (e.g., "a1b2c3d4-e5f6-7890-abcd-ef1234567890").
    """
    return str(uuid.uuid4())


def truncate_text(text: str, max_length: int = 200, suffix: str = "...") -> str:
    """
    Truncate text to a maximum length, adding a suffix if truncated.

    Args:
        text       : The text to truncate.
        max_length : Maximum allowed length.
        suffix     : String to append if text is truncated.

    Returns:
        The original text if within limit, or truncated text with suffix.
    """
    if len(text) <= max_length:
        return text
    return text[: max_length - len(suffix)] + suffix


def format_file_size(size_bytes: int) -> str:
    """
    Convert a file size in bytes to a human-readable string.

    Args:
        size_bytes: File size in bytes.

    Returns:
        A formatted string like "1.5 MB" or "256 KB".
    """
    if size_bytes < 1024:
        return f"{size_bytes} B"
    elif size_bytes < 1024 * 1024:
        return f"{size_bytes / 1024:.1f} KB"
    elif size_bytes < 1024 * 1024 * 1024:
        return f"{size_bytes / (1024 * 1024):.1f} MB"
    else:
        return f"{size_bytes / (1024 * 1024 * 1024):.1f} GB"

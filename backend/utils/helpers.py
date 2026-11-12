# =============================================================================
# FinDecode - General-Purpose Helpers
# =============================================================================
# This module provides general-purpose utility functions used across
# the FinDecode backend. These are small, reusable functions that don't
# belong to a specific domain module.
#
# Functions:
#   - Unique ID generation
#   - Upload filename sanitisation and the stored-name format
#
# Dependencies:
#   - os, re, uuid (standard library)
# =============================================================================

import os
import re
import uuid


def generate_doc_id() -> str:
    """
    Generate a unique document identifier.

    Used to track uploaded documents through the ingestion pipeline
    and link them to their Qdrant collection entries.

    Returns:
        A UUID4 string (e.g., "a1b2c3d4-e5f6-7890-abcd-ef1234567890").
    """
    return str(uuid.uuid4())


# Anything outside this set is replaced, so stored names are safe on every OS.
_UNSAFE_FILENAME_CHARS = re.compile(r"[^A-Za-z0-9._-]+")


def sanitize_filename(filename: str, max_length: int = 100) -> str:
    """
    Reduce an untrusted upload filename to a safe basename.

    Directory parts are dropped, characters outside [A-Za-z0-9._-] are
    replaced with "_", and the stem is shortened so the result (extension
    included) is at most max_length characters.

    Example:
        sanitize_filename("../My Statement (1).pdf") -> "My_Statement_1.pdf"
    """
    # Treat both separators as directory breaks, whatever the server OS.
    basename = filename.replace("\\", "/").rsplit("/", 1)[-1]
    stem, extension = os.path.splitext(basename)
    stem = _UNSAFE_FILENAME_CHARS.sub("_", stem).strip("._") or "document"
    extension = _UNSAFE_FILENAME_CHARS.sub("", extension)[:10]
    return stem[: max(1, max_length - len(extension))] + extension


# Stored upload names are "<uuid4>_<sanitised original name>".
UPLOAD_NAME_PATTERN = re.compile(
    r"^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}_[A-Za-z0-9._-]{1,100}$"
)
_UPLOAD_PREFIX = re.compile(r"^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}_")


def strip_upload_prefix(document_name: str) -> str:
    """Return an uploaded file's own name without the uuid prefix we added.

    Example:
        strip_upload_prefix("1b9d...-..._My_Statement.pdf") -> "My_Statement.pdf"
    """
    return _UPLOAD_PREFIX.sub("", document_name or "")

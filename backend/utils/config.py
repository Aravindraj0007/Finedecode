# =============================================================================
# FinDecode - Configuration Access Helpers
# =============================================================================
# This module provides utility functions for accessing configuration
# values throughout the backend. It wraps the central config.py settings
# with convenience functions for common configuration lookups.
#
# Why this exists:
#   While config.py (in the project root) defines all settings via
#   Pydantic Settings, this utility module provides shorthand functions
#   and derived paths that are frequently needed by other modules.
#
# Usage:
#   from backend.utils.config import get_qdrant_path, get_upload_dir
#
# Dependencies:
#   - config : Central Settings instance
#   - os     : Path operations
# =============================================================================

import os
import sys

# -------------------------------------------------------------------------
# Add the project root to sys.path for config imports.
# -------------------------------------------------------------------------
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

from config import settings


def get_qdrant_path() -> str:
    """
    Return the absolute path to the Qdrant database directory.

    Resolves the QDRANT_PATH setting relative to the project root.
    Creates the directory if it does not exist.

    Returns:
        Absolute path to the Qdrant storage directory.
    """
    path = os.path.abspath(settings.QDRANT_PATH)
    os.makedirs(path, exist_ok=True)
    return path


def get_upload_dir() -> str:
    """
    Return the absolute path to the uploads directory.

    Resolves the UPLOAD_DIR setting relative to the project root.
    Creates the directory if it does not exist.

    Returns:
        Absolute path to the file uploads directory.
    """
    path = os.path.abspath(settings.UPLOAD_DIR)
    os.makedirs(path, exist_ok=True)
    return path


def get_embedding_cache_dir() -> str:
    """
    Return the absolute path to the embedding model cache directory.

    Resolves the EMBEDDING_CACHE_DIR setting relative to the project root.
    Creates the directory if it does not exist.

    Returns:
        Absolute path to the embedding model cache directory.
    """
    path = os.path.abspath(settings.EMBEDDING_CACHE_DIR)
    os.makedirs(path, exist_ok=True)
    return path


def get_data_dir(subdirectory: str = "") -> str:
    """
    Return the absolute path to a data subdirectory.

    Args:
        subdirectory: Optional subdirectory name ("raw", "processed",
                      "chunks", "metadata"). Empty returns the data root.

    Returns:
        Absolute path to the specified data directory.
    """
    base_path = os.path.abspath("./data")
    if subdirectory:
        base_path = os.path.join(base_path, subdirectory)
    os.makedirs(base_path, exist_ok=True)
    return base_path

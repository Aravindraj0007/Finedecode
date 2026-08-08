# =============================================================================
# FinDecode - Centralized Logger
# =============================================================================
# This module provides a centralized logging configuration for the entire
# FinDecode application. All modules should use this logger instead of
# creating their own logging instances.
#
# Features:
#   - Consistent log format across all modules.
#   - Log level configurable via environment variable (LOG_LEVEL).
#   - Console output with colored formatting (via standard logging).
#   - Optional file logging for production deployments.
#
# Usage:
#   from backend.utils.logger import get_logger
#   logger = get_logger(__name__)
#   logger.info("Processing document: %s", filename)
#
# Dependencies:
#   - logging (standard library)
#   - config  : LOG_LEVEL setting
# =============================================================================

import logging
import sys
import os

# -------------------------------------------------------------------------
# Add the project root to sys.path for config imports.
# -------------------------------------------------------------------------
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

from config import settings


# ---------------------------------------------------------------------------
# Log Format Configuration
# ---------------------------------------------------------------------------
# Format: [TIMESTAMP] [LEVEL] [MODULE] — Message
# Example: [2025-01-15 14:30:22] [INFO] [ingestion.pdf_loader] — Loading file...
# ---------------------------------------------------------------------------
LOG_FORMAT = "[%(asctime)s] [%(levelname)s] [%(name)s] — %(message)s"
DATE_FORMAT = "%Y-%m-%d %H:%M:%S"


def get_logger(name: str) -> logging.Logger:
    """
    Create and return a configured logger instance.

    Args:
        name: The name for the logger, typically __name__ of the calling
              module. This appears in the log output as the module identifier.

    Returns:
        A logging.Logger instance configured with the application's
        log format and level from settings.

    Example:
        logger = get_logger(__name__)
        logger.info("Document ingested successfully.")
        logger.error("Failed to connect to Qdrant: %s", error)
    """
    # Create a logger with the given name
    logger = logging.getLogger(name)

    # Set the log level from the application settings
    log_level = getattr(logging, settings.LOG_LEVEL.upper(), logging.INFO)
    logger.setLevel(log_level)

    # Avoid adding duplicate handlers if the logger is already configured
    if not logger.handlers:
        # Console handler — outputs to stdout
        console_handler = logging.StreamHandler(sys.stdout)
        console_handler.setLevel(log_level)

        # Apply the log format
        formatter = logging.Formatter(LOG_FORMAT, datefmt=DATE_FORMAT)
        console_handler.setFormatter(formatter)

        # Attach the handler to the logger
        logger.addHandler(console_handler)

    return logger

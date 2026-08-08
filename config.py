# =============================================================================
# FinDecode - Central Configuration
# =============================================================================
# This module provides a single source of truth for all application settings.
# It uses Pydantic Settings to automatically load values from the .env file
# and environment variables, with type validation and sensible defaults.
#
# Usage:
#   from config import settings
#   print(settings.LLM_MODEL_NAME)
# =============================================================================

from pydantic_settings import BaseSettings, SettingsConfigDict


# ---------------------------------------------------------------------------
# Folder-Name → Short-Code Mapping
# ---------------------------------------------------------------------------
# The actual folder names in data/raw/ do not always match the short
# institution code we want in metadata.  This dictionary maps each
# lowercase folder name to its canonical short code.
#
# Any folder NOT listed here will have its name uppercased as-is.
# ---------------------------------------------------------------------------
FOLDER_TO_INSTITUTION: dict[str, str] = {
    "sbi": "SBI",
    "hdfc": "HDFC",
    "icici": "ICICI",
    "axis bank": "AXIS",
    "kotak_mahindra": "KOTAK",
    "bob_reduced": "BOB",
    "canara_bank": "CANARA",
    "union bank of india": "UNION",
    "indian bank": "INDIAN_BANK",
    "rbi": "RBI",
}

# ---------------------------------------------------------------------------
# Regulator Sources
# ---------------------------------------------------------------------------
# Institutions listed here are classified with source_type = "regulator"
# instead of "bank".  RBI is a regulatory body, not a bank.
# ---------------------------------------------------------------------------
REGULATOR_SOURCES: set[str] = set()


class Settings(BaseSettings):
    """
    Application settings loaded from environment variables and .env file.

    All settings are grouped by their functional area and include descriptive
    comments explaining their purpose and expected values.
    """

    # -------------------------------------------------------------------------
    # LLM Configuration (Llama-3.3-70b-versatile via API)
    # -------------------------------------------------------------------------
    # These settings control the connection to the Large Language Model
    # used for generating grounded answers to banking queries.
    # The LLM is accessed via an API (e.g., Groq, Together AI) — no local
    # model hosting is required.
    # -------------------------------------------------------------------------
    LLM_API_BASE_URL: str = "https://api.groq.com/openai/v1"
    LLM_API_KEY: str = "your_groq_api_key_here"
    LLM_MODEL_NAME: str = "llama-3.3-70b-versatile"
    LLM_TEMPERATURE: float = 0.1
    LLM_MAX_TOKENS: int = 500

    # -------------------------------------------------------------------------
    # Sarvam AI Configuration (translation, speech-to-text, text-to-speech)
    # -------------------------------------------------------------------------
    # Leave unset in source control.  Provide this value in the local .env file.
    SARVAM_API_KEY: str = ""

    # -------------------------------------------------------------------------
    # Embedding Model Configuration (BAAI/bge-m3)
    # -------------------------------------------------------------------------
    # These settings define which embedding model to use for converting
    # document chunks and queries into vector representations.
    # -------------------------------------------------------------------------
    EMBEDDING_MODEL_NAME: str = "BAAI/bge-m3"
    EMBEDDING_DEVICE: str = "cuda"
    EMBEDDING_CACHE_DIR: str = "./models/embeddings"
    EMBEDDING_BATCH_SIZE: int = 16

    # -------------------------------------------------------------------------
    # Parent-Child Chunking Configuration
    # -------------------------------------------------------------------------
    # Parent chunks are larger, providing broader document context.
    # Child chunks are smaller, providing precise retrieval granularity.
    # Children are generated FROM their corresponding parent's text.
    # -------------------------------------------------------------------------
    PARENT_CHUNK_SIZE: int = 2000
    PARENT_CHUNK_OVERLAP: int = 200
    CHILD_CHUNK_SIZE: int = 500
    CHILD_CHUNK_OVERLAP: int = 50

    # -------------------------------------------------------------------------
    # Qdrant Vector Database Configuration
    # -------------------------------------------------------------------------
    # Qdrant runs in embedded mode (local filesystem), so no separate
    # server is needed. These settings define storage paths and
    # collection names for organizing the vector data.
    # -------------------------------------------------------------------------
    QDRANT_PATH: str = "./qdrant_db"
    QDRANT_BANK_COLLECTION: str = "bank_knowledge"
    QDRANT_UPLOADED_COLLECTION: str = "uploaded_documents"
    QDRANT_BATCH_SIZE: int = 64

    # -------------------------------------------------------------------------
    # Retrieval Configuration
    # -------------------------------------------------------------------------
    # Controls the default retrieval behaviour used by the RAG pipeline.
    # RETRIEVAL_SCORE_THRESHOLD: results below this cosine similarity score
    # are discarded. Set to 0.0 to return all results.
    # -------------------------------------------------------------------------
    RETRIEVAL_TOP_K: int = 5
    RETRIEVAL_SCORE_THRESHOLD: float = 0.0

    # -------------------------------------------------------------------------
    # Raw Data Directory
    # -------------------------------------------------------------------------
    # Path to the directory containing the raw source documents organised
    # into sub-folders by institution (e.g. data/raw/SBI/, data/raw/RBI/).
    # -------------------------------------------------------------------------
    RAW_DATA_DIR: str = "./data/raw"

    # -------------------------------------------------------------------------
    # File Upload Configuration
    # -------------------------------------------------------------------------
    # Controls where uploaded files are stored and maximum allowed size.
    # Files are saved in the session_documents subdirectory.
    # -------------------------------------------------------------------------
    UPLOAD_DIR: str = "./backend/uploads/session_documents"
    MAX_UPLOAD_SIZE_MB: int = 20

    # -------------------------------------------------------------------------
    # Application Settings
    # -------------------------------------------------------------------------
    # General server and logging configuration.
    # -------------------------------------------------------------------------
    APP_HOST: str = "0.0.0.0"
    APP_PORT: int = 8000
    APP_DEBUG: bool = True
    LOG_LEVEL: str = "INFO"

    # -------------------------------------------------------------------------
    # Pydantic Settings Configuration
    # -------------------------------------------------------------------------
    # Tells Pydantic to read values from the .env file located at the
    # project root. Environment variables take priority over .env values.
    # -------------------------------------------------------------------------
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )


# ---------------------------------------------------------------------------
# Singleton instance — import this throughout the application.
# ---------------------------------------------------------------------------
settings = Settings()

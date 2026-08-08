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
    LLM_TEMPERATURE: float = 0.3
    LLM_MAX_TOKENS: int = 2048

    # -------------------------------------------------------------------------
    # Embedding Model Configuration (BAAI/bge-m3)
    # -------------------------------------------------------------------------
    # These settings define which embedding model to use for converting
    # document chunks and queries into vector representations.
    # -------------------------------------------------------------------------
    EMBEDDING_MODEL_NAME: str = "BAAI/bge-m3"
    EMBEDDING_DEVICE: str = "cpu"
    EMBEDDING_CACHE_DIR: str = "./models/embeddings"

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

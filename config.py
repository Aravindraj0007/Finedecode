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
REGULATOR_SOURCES: set[str] = {"RBI"}


class Settings(BaseSettings):
    """
    Application settings loaded from environment variables and .env file.

    All settings are grouped by their functional area and include descriptive
    comments explaining their purpose and expected values.
    """

    # -------------------------------------------------------------------------
    # LLM Configuration (openai/gpt-oss-120b via Groq's OpenAI-compatible API)
    # -------------------------------------------------------------------------
    # These settings control the connection to the Large Language Model
    # used for generating grounded answers to banking queries.
    # The LLM is accessed via an API (e.g., Groq, Together AI) — no local
    # model hosting is required.
    # -------------------------------------------------------------------------
    LLM_API_BASE_URL: str = "https://api.groq.com/openai/v1"
    LLM_API_KEY: str = "your_groq_api_key_here"
    LLM_MODEL_NAME: str = "openai/gpt-oss-120b"
    LLM_TEMPERATURE: float = 0.1
    # gpt-oss is a reasoning model: its hidden reasoning tokens count against
    # this limit, so 500 risked cutting the JSON answer off mid-object.
    LLM_MAX_TOKENS: int = 1500
    # Ask the provider for a guaranteed JSON object (response_format).
    LLM_JSON_MODE: bool = True
    # Optional relevance gate: if every retrieved source's rerank_score is
    # below this value, skip the LLM and answer "not found". None = off.
    MIN_RERANK_SCORE: float | None = None
    # Disable client retries below; this is a per-call deadline, not a whole
    # pipeline deadline, so a slow provider cannot silently consume the request.
    LLM_TIMEOUT_SECONDS: float = 35.0
    # "groq" (any OpenAI-compatible API, production) or "file_bridge" (offline
    # evaluation: requests/responses exchanged as files; see generation/file_bridge.py).
    LLM_PROVIDER: str = "groq"
    LLM_BRIDGE_DIR: str = "./.eval/bridge"
    LLM_BRIDGE_TIMEOUT_SECONDS: float = 3600.0
    # Route chat through the LangGraph agent (backend/agent/) instead of the
    # fixed retrieve -> generate pipeline. Off by default until the eval
    # shows it is better; see docs/AGENT.md.
    AGENT_MODE: bool = False
    # Agent only: a top rerank score below this counts as weak evidence and
    # triggers one query rewrite + retry. Not a refusal threshold (that is
    # MIN_RERANK_SCORE). Starting value; calibrate on eval data.
    AGENT_WEAK_EVIDENCE_SCORE: float = 0.2
    # Agent only: after the deterministic number check passes, also ask the
    # LLM verifier. Turn off to measure in the eval whether it adds value.
    AGENT_LLM_VERIFY: bool = True

    # -------------------------------------------------------------------------
    # Sarvam AI Configuration (translation, speech-to-text, text-to-speech)
    # -------------------------------------------------------------------------
    # Leave unset in source control.  Provide this value in the local .env file.
    SARVAM_API_KEY: str = ""
    SARVAM_TIMEOUT_SECONDS: float = 30.0

    # -------------------------------------------------------------------------
    # Embedding Model Configuration (BAAI/bge-m3)
    # -------------------------------------------------------------------------
    # These settings define which embedding model to use for converting
    # document chunks and queries into vector representations.
    # -------------------------------------------------------------------------
    EMBEDDING_MODEL_NAME: str = "BAAI/bge-m3"
    EMBEDDING_DEVICE: str = "cpu"
    EMBEDDING_CACHE_DIR: str = "./models/embeddings"
    EMBEDDING_BATCH_SIZE: int = 16

    # Cross-encoder reranking runs after vector retrieval.  Keep a larger
    # candidate set for Qdrant, then pass only the best evidence to the LLM.
    RERANKER_MODEL_NAME: str = "BAAI/bge-reranker-v2-m3"
    RERANKER_DEVICE: str = "cpu"
    RERANKER_CACHE_DIR: str = "./models/embeddings"
    RERANKER_BATCH_SIZE: int = 4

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
    # RETRIEVAL_INITIAL_TOP_K candidates come from Qdrant; the cross-encoder
    # keeps the best RETRIEVAL_TOP_N for the LLM.
    # -------------------------------------------------------------------------
    RETRIEVAL_INITIAL_TOP_K: int = 20
    RETRIEVAL_TOP_N: int = 5
    QDRANT_TIMEOUT_SECONDS: float = 15.0
    PIPELINE_TIMEOUT_SECONDS: float = 180.0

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
    # Uploaded files and their vectors are deleted at startup once older
    # than this; users can also delete an upload themselves.
    UPLOAD_RETENTION_HOURS: float = 24.0

    # -------------------------------------------------------------------------
    # Application Settings
    # -------------------------------------------------------------------------
    # General server and logging configuration.
    # -------------------------------------------------------------------------
    APP_HOST: str = "0.0.0.0"
    APP_PORT: int = 8000
    # Enables uvicorn auto-reload; keep off unless developing locally.
    APP_DEBUG: bool = False
    LOG_LEVEL: str = "INFO"
    CORS_ORIGINS: list[str] = ["http://localhost:5173", "http://127.0.0.1:5173"]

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

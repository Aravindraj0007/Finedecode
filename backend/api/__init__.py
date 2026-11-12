# =============================================================================
# FinDecode - API Package Initializer
# =============================================================================
# This file marks the backend/api/ directory as a Python package.
# It contains the API route handlers:
#   - chat.py   : Banking questions (text or voice), document Q&A, speech
#   - upload.py : PDF upload and delete
#   - health.py : Health check endpoint for monitoring
#
# Request Flow:
#   React Frontend → FastAPI routes → (Sarvam translation) → retrieval
#   (backend/retrieval) → cited answer (backend/generation, or the LangGraph
#   agent in backend/agent when AGENT_MODE is on) → JSON response
# =============================================================================

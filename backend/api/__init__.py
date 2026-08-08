# =============================================================================
# FinDecode - API Package Initializer
# =============================================================================
# This file marks the backend/api/ directory as a Python package.
# It contains the API route handlers:
#   - chat.py   : Endpoints for banking queries and document Q&A
#   - upload.py : Endpoints for file uploads (PDF, DOCX, images, text)
#   - health.py : Health check endpoint for monitoring
#
# Request Flow:
#   React Frontend → FastAPI API Routes → Rule-Based Request Classifier
#   → Retrieval Agent → Response Agent → JSON Response
# =============================================================================

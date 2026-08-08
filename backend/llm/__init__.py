# =============================================================================
# FinDecode - LLM Package Initializer
# =============================================================================
# This file marks the backend/llm/ directory as a Python package.
# It contains the Large Language Model integration modules:
#
#   - llama_api_client.py : Client wrapper for Llama-3.3-70b-versatile
#                           accessed via an API endpoint (Groq, Together AI,
#                           or any OpenAI-compatible service).
#   - prompts.py          : System prompt templates for the banking assistant.
#
# Note:
#   Llama-3.3-70b-versatile is accessed through an API — the model is NOT
#   hosted locally. This means no local GPU resources are consumed for LLM
#   inference, and the model weights are not stored locally.
# =============================================================================

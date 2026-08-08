# =============================================================================
# FinDecode - Routing Package Initializer
# =============================================================================
# This file marks the backend/routing/ directory as a Python package.
# It contains the rule-based request classification logic:
#
#   - request_classifier.py : Deterministic classifier that routes requests
#                             based on whether the user submitted a query
#                             alone or a query with an uploaded document.
#
# Design Decision:
#   FinDecode uses a simple rule-based classifier instead of a LLM-powered
#   Supervisor Agent. This provides deterministic, fast, and cost-effective
#   routing without consuming LLM tokens for intent detection.
# =============================================================================

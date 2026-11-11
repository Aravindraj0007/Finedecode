# =============================================================================
# FinDecode - Agents Package Initializer
# =============================================================================
# This file marks the backend/agents/ directory as a Python package.
# It contains the two agent modules in the FinDecode pipeline:
#
#   - retrieval_agent.py  : Retrieval Agent — applies metadata filters,
#                           embeds the query, searches Qdrant for child
#                           chunks, retrieves parent context, and builds
#                           the evidence context.
#   - response_agent.py   : Response Agent — uses Llama-3.3-70b-versatile
#                           to generate grounded answers with citations.
#
# Note:
#   Request routing (bank knowledge vs uploaded document) is a two-line
#   rule in backend/api/chat.py.
# =============================================================================

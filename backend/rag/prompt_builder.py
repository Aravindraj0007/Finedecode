# =============================================================================
# FinDecode - Prompt Builder
# =============================================================================
# This module constructs the final prompt sent to Llama-3.3-70b-versatile.
# It combines the system prompt, retrieved parent-child context, and user
# query into a structured format that guides the LLM to generate accurate,
# grounded answers with citations.
#
# Prompt Structure:
#   1. System Prompt    : Instructions for the LLM's behavior and role.
#   2. Context Block    : Parent-child evidence context with source metadata.
#   3. User Query       : The user's original question.
#   4. Response Format  : Instructions for citation and answer formatting.
#
# Dependencies:
#   - backend.llm.prompts : System prompt templates
# =============================================================================


# ---------------------------------------------------------------------------
# TODO: Implement the prompt builder
# ---------------------------------------------------------------------------
# def build_prompt(
#     query: str,
#     context: str,
#     query_type: str = "query_only"
# ) -> list[dict]:
#     """
#     Build the full message list for the LLM API call.
#
#     Selects the appropriate system prompt template based on query_type
#     and assembles the messages in OpenAI chat format.
#
#     Args:
#         query      : The user's question.
#         context    : Assembled parent-child context from the context builder.
#         query_type : "query_only" or "query_with_document".
#
#     Returns:
#         A list of message dicts in the OpenAI chat format:
#             [
#                 {"role": "system", "content": "..."},
#                 {"role": "user", "content": "..."}
#             ]
#     """
#     pass
# ---------------------------------------------------------------------------

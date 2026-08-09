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
# Prompt Builder Implementation
# ---------------------------------------------------------------------------
def build_prompt(
    query: str,
    context: dict,
    query_type: str = "query_only"
) -> list[dict]:
    """
    Build the full message list for the LLM API call.

    Selects the appropriate system prompt template based on query_type
    and assembles the messages in OpenAI chat format.

    Args:
        query      : The user's question.
        context    : Assembled parent-child context from the context builder (as a dict).
        query_type : "query_only" or "query_with_document".

    Returns:
        A list of message dicts in the OpenAI chat format:
            [
                {"role": "system", "content": "..."},
                {"role": "user", "content": "..."}
            ]
    """
    from backend.llm.prompts import BANKING_ASSISTANT_PROMPT, DOCUMENT_QA_PROMPT, NO_CONTEXT_PROMPT, _CITATION_JSON_RULES
    import logging

    logger = logging.getLogger(__name__)

    # Extract the formatted context string
    formatted_context = context.get("formatted_context", "").strip()

    if not formatted_context:
        # If there's no context, use the NO_CONTEXT_PROMPT (though response agent might handle this directly)
        system_content = NO_CONTEXT_PROMPT
        user_content = query
        logger.info("[prompt_builder] No context found. Using NO_CONTEXT_PROMPT.")
    else:
        # Select prompt based on query_type
        if query_type == "query_with_document":
            template = DOCUMENT_QA_PROMPT
        else:
            template = BANKING_ASSISTANT_PROMPT
            
        system_content = template.format(
            context=formatted_context,
            query=query,
            citation_rules=_CITATION_JSON_RULES,
        )
        
        # User content is cleanly separated
        user_content = query

    messages = [
        {"role": "system", "content": system_content},
        {"role": "user", "content": user_content}
    ]

    return messages
# ---------------------------------------------------------------------------

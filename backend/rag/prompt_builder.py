# =============================================================================
# FinDecode - Prompt Builder
# =============================================================================
# Builds the chat messages sent to the LLM.
#
# Prompt Structure (prompt-injection safe):
#   1. System message : fixed instructions only (role, rules, JSON format).
#                       No retrieved text and no user text ever goes here.
#   2. User message   : <documents> block with the numbered sources, followed
#                       by the user's question.
#
# Retrieved text can come from user-uploaded files, so any literal
# <documents>/</documents> tag inside it is neutralised; otherwise a document
# could close the block early and pose as instructions outside it.
#
# Dependencies:
#   - backend.llm.prompts : System prompt templates
# =============================================================================

import logging
import re

from backend.llm.prompts import BANKING_ASSISTANT_PROMPT, DOCUMENT_QA_PROMPT, NO_CONTEXT_PROMPT

logger = logging.getLogger(__name__)

# Query types: a general banking question, or one about an uploaded document.
QUERY_ONLY = "query_only"
QUERY_WITH_DOCUMENT = "query_with_document"

# Matches <documents>, </documents>, < / DOCUMENTS > etc.
_DOCUMENTS_TAG = re.compile(r"<\s*(/?)\s*documents\s*>", re.IGNORECASE)


def neutralise_document_tags(text: str) -> str:
    """Rewrite <documents>-style tags as [documents] so they cannot open/close the block."""
    return _DOCUMENTS_TAG.sub(r"[\1documents]", text)


def build_prompt(
    query: str,
    context: dict,
    query_type: str = QUERY_ONLY,
) -> list[dict]:
    """
    Build the full message list for the LLM API call.

    Args:
        query      : The user's question.
        context    : Output of context_builder.build_context().
        query_type : QUERY_ONLY or QUERY_WITH_DOCUMENT.

    Returns:
        [{"role": "system", "content": ...}, {"role": "user", "content": ...}]
    """
    formatted_context = context.get("formatted_context", "").strip()

    if not formatted_context:
        logger.info("[prompt_builder] No context found. Using NO_CONTEXT_PROMPT.")
        system_content = NO_CONTEXT_PROMPT
        user_content = query
    else:
        if query_type == QUERY_WITH_DOCUMENT:
            system_content = DOCUMENT_QA_PROMPT
        else:
            system_content = BANKING_ASSISTANT_PROMPT
        user_content = (
            "<documents>\n"
            f"{neutralise_document_tags(formatted_context)}\n"
            "</documents>\n\n"
            f"Question: {neutralise_document_tags(query)}"
        )

    return [
        {"role": "system", "content": system_content},
        {"role": "user", "content": user_content},
    ]

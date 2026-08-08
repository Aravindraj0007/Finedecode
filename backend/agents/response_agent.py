# =============================================================================
# FinDecode - Response Agent
# =============================================================================
# The Response Agent is the final stage in the FinDecode pipeline. It
# receives the assembled evidence context from the Retrieval Agent and
# generates a grounded, accurate answer using Llama-3.3-70b-versatile.
#
# Responsibilities:
#
#   1. Answer Generation
#      - Use the retrieved parent-child context and user query to generate
#        a clear, accurate answer grounded in the source documents.
#      - Ensure the answer directly addresses the user's question.
#
#   2. Banking Policy Explanation
#      - Translate complex banking jargon into simple, understandable
#        language for the end user.
#      - Provide step-by-step explanations when appropriate.
#
#   3. Citation Provision
#      - Include references to the source documents (document name,
#        page number, bank name) so users can verify the information.
#      - Format citations clearly within the response.
#      - Avoid making unsupported claims beyond the retrieved evidence.
#
# Invocation:
#   The Response Agent is called after the Retrieval Agent returns
#   the evidence context. It is a plain Python function/class — no
#   LangGraph or Supervisor Agent is involved.
#
# Dependencies:
#   - backend.llm.llama_api_client : Llama-3.3-70b-versatile API client
#   - backend.llm.prompts          : System prompt templates
#   - backend.rag.prompt_builder   : Final prompt construction
# =============================================================================


# ---------------------------------------------------------------------------
# Response Agent Implementation
# ---------------------------------------------------------------------------
def run_response(
    query: str,
    context: dict,
    sources: list = None,
    query_type: str = "query_only"
) -> dict:
    """
    Response Agent — Generates grounded answers with citations.

    Steps:
        1. Select the appropriate system prompt template based on
           query_type ("query_only" vs "query_with_document").
        2. Build the final prompt (system prompt + context + query).
        3. Call Llama-3.3-70b-versatile via the API client.
        4. Parse the response to extract the answer and citations.
        5. Return the structured response.

    Args:
        query      : The user's original question.
        context    : Evidence context dictionary from the Context Builder.
        sources    : (Legacy/Optional) Source metadata list for citation formatting.
        query_type : "query_only" or "query_with_document".

    Returns:
        A dictionary containing:
            - "answer" (str)    : The generated grounded answer.
            - "citations" (list): Source citations referenced in the answer (mapped from context).
            - "model" (str)     : Name of the LLM model used.
    """
    from backend.rag.prompt_builder import build_prompt
    from backend.llm.llama_api_client import generate_response
    from backend.llm.prompts import NO_CONTEXT_PROMPT
    from config import settings
    import logging

    logger = logging.getLogger(__name__)

    # 1. Handle empty context gracefully
    if not context or not context.get("formatted_context", "").strip():
        logger.info("[response_agent] No context provided. Returning 'information not found' response.")
        return {
            "answer": "The requested information could not be found in the available documents.",
            "citations": [],
            "model": settings.LLM_MODEL_NAME
        }

    # 2. Build Prompt
    logger.info("[response_agent] Building prompt...")
    messages = build_prompt(query=query, context=context, query_type=query_type)

    # 3. Call Llama-3.3-70b-versatile via API
    logger.info(f"[response_agent] Calling Llama API ({settings.LLM_MODEL_NAME})...")
    try:
        answer = generate_response(messages=messages)
    except Exception as e:
        logger.error(f"[response_agent] Error during response generation: {e}")
        raise e

    # 4. Construct unique user-facing citations deterministically
    unique_citations = []
    seen = set()
    context_sources = context.get("sources", [])
    
    for s in context_sources:
        institution = s.get("institution", "Unknown")
        doc_name = s.get("document_name", "Unknown")
        page = s.get("page", 0)
        
        # We only want to cite valid parent_child relationships, or at least sources with actual context
        cit_key = (institution, doc_name, page)
        if cit_key not in seen:
            seen.add(cit_key)
            unique_citations.append({
                "institution": institution,
                "document_name": doc_name,
                "page": page,
                "category": s.get("category", "")
            })

    # 5. Return structured response
    return {
        "answer": answer.strip(),
        "citations": unique_citations,
        "model": settings.LLM_MODEL_NAME
    }
# ---------------------------------------------------------------------------

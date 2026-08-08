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
# TODO: Implement the Response Agent function
# ---------------------------------------------------------------------------
# def run_response(
#     query: str,
#     context: str,
#     sources: list = None,
#     query_type: str = "query_only"
# ) -> dict:
#     """
#     Response Agent — Generates grounded answers with citations.
#
#     Steps:
#         1. Select the appropriate system prompt template based on
#            query_type ("query_only" vs "query_with_document").
#         2. Build the final prompt (system prompt + context + query).
#         3. Call Llama-3.3-70b-versatile via the API client.
#         4. Parse the response to extract the answer and citations.
#         5. Return the structured response.
#
#     Args:
#         query      : The user's original question.
#         context    : Evidence context from the Retrieval Agent.
#         sources    : Source metadata list for citation formatting.
#         query_type : "query_only" or "query_with_document".
#
#     Returns:
#         A dictionary containing:
#             - "answer" (str)    : The generated grounded answer.
#             - "citations" (list): Source citations referenced in the answer.
#             - "model" (str)     : Name of the LLM model used.
#     """
#     pass
# ---------------------------------------------------------------------------

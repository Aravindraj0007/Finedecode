"""Generation: turn retrieved evidence into a cited answer.

    answer.py      run_response(): prompt -> LLM -> JSON -> verified citations
    prompts.py     answer prompts and build_prompt() (documents kept in the user message)
    llm_client.py  the OpenAI-compatible client (Groq by default) and JSON parsing
    usage.py       per-request token / latency totals
"""

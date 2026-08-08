import os
import sys
import logging
from typing import Optional

# Add the project root to the Python path
sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from backend.rag.retriever import retrieve
from backend.rag.parent_child_retriever import restore_parent_context
from backend.rag.context_builder import build_context
from backend.agents.response_agent import run_response
from config import settings

logging.basicConfig(level=logging.INFO, format="%(asctime)s - %(levelname)s - %(message)s")
logger = logging.getLogger(__name__)

def run_test(test_name: str, query: str, filters: Optional[dict] = None, force_empty_context: bool = False, bad_key: bool = False):
    print(f"\n{'='*60}")
    print(f"TEST: {test_name}")
    print(f"QUERY: {query}")
    print(f"{'='*60}")

    # 1. Retrieval
    retrieval_results = retrieve(query=query, top_k=3, filters=filters)
    
    # 2. Parent Restoration
    restored = restore_parent_context(retrieval_results)
    
    # 3. Context Builder
    context_dict = build_context(query=query, restored_results=restored)
    
    if force_empty_context:
        logger.info("Forcing empty context for test.")
        context_dict = {}

    original_key = settings.LLM_API_KEY
    if bad_key:
        logger.info("Injecting bad API key for test.")
        settings.LLM_API_KEY = "sk-badkey"

    # 4. Response Agent
    try:
        response = run_response(query=query, context=context_dict)
        
        print("\nLLAMA RESPONSE:")
        print(response["answer"])
        print("\nFINAL SOURCES:")
        for i, source in enumerate(response["citations"], 1):
            print(f"  [{i}] {source['institution']} — {source['document_name']}, page {source['page']}")
            
    except Exception as e:
        print(f"\n[EXPECTED ERROR (API Failure Test)]: {e}")
    finally:
        if bad_key:
            settings.LLM_API_KEY = original_key

    print(f"{'='*60}\n")

if __name__ == "__main__":
    print("==================================================")
    print("FINDECODE RESPONSE AGENT TEST SUITE")
    print("==================================================")
    
    # Check API key configuration silently
    if not settings.LLM_API_KEY or settings.LLM_API_KEY == "your_groq_api_key_here":
        print("WARNING: LLM_API_KEY is not set or using default template value.")
        print("Tests requiring API calls may fail.")

    # 1. SBI Home Loans (Institution filtering optional, but good for testing)
    run_test(
        test_name="REQUIRED TEST 1 — SBI",
        query="What are the eligibility criteria for SBI home loans?",
        filters={"institution": "SBI"}
    )

    # 2. HDFC Savings Account
    run_test(
        test_name="REQUIRED TEST 2 — HDFC",
        query="What are the requirements for opening an HDFC savings account?",
        filters={"institution": "HDFC"}
    )

    # 3. Multi-institution
    run_test(
        test_name="REQUIRED TEST 3 — MULTI-INSTITUTION",
        query="Compare SBI and HDFC savings account requirements.",
    )

    # 4. Information Not Found (Weather)
    run_test(
        test_name="REQUIRED TEST 4 — INFORMATION NOT FOUND",
        query="What is the weather forecast for tomorrow?",
    )

    # 5. Missing Context
    run_test(
        test_name="REQUIRED TEST 5 — MISSING CONTEXT",
        query="What is the minimum balance?",
        force_empty_context=True
    )

    # 6. Numerical Fact
    run_test(
        test_name="REQUIRED TEST 6 — NUMERICAL FACT",
        query="What is the exact penalty charge for premature withdrawal of fixed deposits in ICICI bank?",
        filters={"institution": "ICICI"}
    )

    # 8. API Failure (Test 7 is manual verification of output)
    run_test(
        test_name="REQUIRED TEST 8 — API FAILURE",
        query="Tell me about SBI home loans.",
        bad_key=True
    )

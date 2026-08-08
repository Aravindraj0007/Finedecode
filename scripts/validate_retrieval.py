# =============================================================================
# FinDecode - Retrieval Validation Script
# =============================================================================
# This script tests retrieval quality after ingestion by embedding a query,
# searching Qdrant, and displaying the top-k child matches with their
# corresponding parent context.
#
# Usage:
#   uv run python scripts/validate_retrieval.py "your query here"
#   uv run python scripts/validate_retrieval.py "What is SBI minimum balance?"
#
# What it does:
#   1. Embeds the query using BAAI/bge-m3 (CUDA when available).
#   2. Searches the bank_knowledge Qdrant collection.
#   3. Returns top-5 child matches.
#   4. Displays: score, institution, document, page, child_text, parent_text.
#
# What it does NOT do:
#   - Call Llama-3.3-70b-versatile.
#   - Generate an AI response.
#   - This only validates retrieval quality.
#
# Dependencies:
#   - backend.ingestion.embedder   : embed_query
#   - backend.rag.qdrant_manager   : search_vectors, get_collection_info
#   - config                       : settings
# =============================================================================

import sys
import os

# Force stdout to utf-8 to prevent Windows cp1252 crashes on symbols like ₹
if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")

from pathlib import Path

# -------------------------------------------------------------------------
# Ensure project root is on sys.path for imports
# -------------------------------------------------------------------------
PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

from config import settings
from backend.ingestion.embedder import embed_query, print_device_info
from backend.rag.qdrant_manager import search_vectors, get_collection_info


def run_retrieval_test(query: str, top_k: int = 5, institution_filter: str = None) -> None:
    """
    Run a retrieval test against the Qdrant bank_knowledge collection.

    Args:
        query: The search query string.
        top_k: Number of results to return.
        institution_filter: Optional institution code to filter by (e.g., 'BOB').
    """
    collection_name = settings.QDRANT_BANK_COLLECTION

    # =====================================================================
    # 1. Print device info
    # =====================================================================
    print("\n" + "=" * 60)
    print("FinDecode — Retrieval Validation")
    print("=" * 60)
    device_info = print_device_info()

    # =====================================================================
    # 2. Check collection exists and has data
    # =====================================================================
    collection_info = get_collection_info(collection_name)
    print(f"\nCollection     : {collection_name}")
    print(f"Exists         : {collection_info['exists']}")
    print(f"Points count   : {collection_info['points_count']}")

    if not collection_info["exists"] or collection_info["points_count"] == 0:
        print("\n✗ Collection is empty or does not exist.")
        print("  Run ingestion first:")
        print("    uv run python -m backend.ingestion.ingest_bank SBI")
        sys.exit(1)

    # =====================================================================
    # 3. Embed the query
    # =====================================================================
    print(f"\nQuery          : \"{query}\"")
    print(f"Top-k          : {top_k}")
    print("\nEmbedding query...")
    query_vector = embed_query(query)
    print(f"Query vector   : [{query_vector[0]:.6f}, {query_vector[1]:.6f}, ... ] (dim={len(query_vector)})")

    # =====================================================================
    # 4. Search Qdrant
    # =====================================================================
    print("\nSearching Qdrant...")
    
    query_filter = None
    if institution_filter:
        print(f"Applying filter: institution = {institution_filter}")
        from qdrant_client.models import Filter, FieldCondition, MatchValue
        query_filter = Filter(
            must=[
                FieldCondition(
                    key="institution",
                    match=MatchValue(value=institution_filter)
                )
            ]
        )

    results = search_vectors(
        collection_name=collection_name,
        query_vector=query_vector,
        top_k=top_k,
        query_filter=query_filter
    )

    if not results:
        print("\n✗ No results found.")
        sys.exit(1)

    # =====================================================================
    # 5. Display results
    # =====================================================================
    print(f"\n{'=' * 60}")
    print(f"TOP {len(results)} RESULTS")
    print(f"{'=' * 60}")

    for i, result in enumerate(results, 1):
        payload = result["payload"]
        score = result["score"]

        print(f"\n{'-' * 60}")
        print(f"Result #{i}")
        print(f"{'-' * 60}")
        print(f"  Score        : {score:.4f}")
        print(f"  Institution  : {payload.get('institution', 'N/A')}")
        print(f"  Source type  : {payload.get('source_type', 'N/A')}")
        print(f"  Source       : {payload.get('source', 'N/A')}")
        print(f"  Document     : {payload.get('document_name', 'N/A')}")
        print(f"  Category     : {payload.get('category', 'N/A')}")
        print(f"  Page         : {payload.get('page', 'N/A')}")
        print(f"  Parent ID    : {payload.get('parent_id', 'N/A')}")
        print(f"  Child ID     : {payload.get('child_id', 'N/A')}")
        print()
        print(f"  CHILD TEXT:")
        child_text = payload.get("child_text", "N/A")
        # Indent child text for readability
        for line in child_text.split("\n"):
            print(f"    {line}")
        print()
        print(f"  PARENT TEXT (broader context):")
        parent_text = payload.get("parent_text", "N/A")
        # Show first 500 chars of parent to keep output manageable
        truncated = parent_text[:500]
        if len(parent_text) > 500:
            truncated += "..."
        for line in truncated.split("\n"):
            print(f"    {line}")

    # =====================================================================
    # 6. Summary
    # =====================================================================
    print(f"\n{'=' * 60}")
    print("RETRIEVAL SUMMARY")
    print(f"{'=' * 60}")
    print(f"  Query                : \"{query}\"")
    print(f"  Results returned     : {len(results)}")
    print(f"  Best score           : {results[0]['score']:.4f}")
    print(f"  Best institution     : {results[0]['payload'].get('institution', 'N/A')}")
    print(f"  Best document        : {results[0]['payload'].get('document_name', 'N/A')}")
    print(f"  Embedding device     : {device_info['device']}")
    print(f"  Collection           : {collection_name}")
    print(f"  Collection vectors   : {collection_info['points_count']}")
    print(f"{'=' * 60}")
    print("\n  NOTE: This is retrieval validation only.")
    print("  No LLM response was generated.")
    print("  The Llama-3.3-70b-versatile response agent is a later phase.\n")


if __name__ == "__main__":
    if len(sys.argv) < 2:
        print("Usage: uv run python scripts/validate_retrieval.py \"your query\"")
        print("\nExample:")
        print('  uv run python scripts/validate_retrieval.py "What is the minimum balance for SBI savings account?"')
        sys.exit(1)

    query_text = " ".join(sys.argv[1:])
    run_retrieval_test(query_text)

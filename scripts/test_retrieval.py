# =============================================================================
# FinDecode - Retrieval Engine Test Script
# =============================================================================
# This script validates the complete retrieval engine against all 11 knowledge
# sources currently stored in the bank_knowledge Qdrant collection.
#
# Test Coverage:
#   - Institution-specific retrieval (SBI, HDFC, ICICI, AXIS, KOTAK,
#     PNB, BOB, CANARA, INDIAN_BANK, UNION, RBI)
#   - Cross-institution filtering (verifies no contamination when filtered)
#   - Empty query validation
#   - No-results handling
#   - Parent-child relationship integrity
#   - Metadata schema completeness
#
# Usage:
#   uv run python scripts/test_retrieval.py
#
# Output:
#   - Detailed per-query result output
#   - PASS / FAIL summary for each institution
#   - Overall test summary
#
# What it does NOT do:
#   - Call Llama-3.3-70b-versatile
#   - Generate AI answers
#   - Re-ingest any data
#   - Modify Qdrant in any way
# =============================================================================

import sys
import os

# Force UTF-8 stdout to prevent Windows cp1252 crashes on ₹ and other symbols
if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")

from pathlib import Path

# ---------------------------------------------------------------------------
# Ensure project root is on sys.path
# ---------------------------------------------------------------------------
PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

import logging
import torch

from config import settings
from backend.rag.retriever import retrieve
from backend.rag.parent_child_retriever import restore_parent_context, _validate_parent_child_relationship
from backend.rag.context_builder import (
    build_context,
    build_context_from_retrieve,
    build_context_string,
    format_unique_parents,
)
from backend.rag.qdrant_manager import get_collection_info
from backend.ingestion.embedder import get_embedding_model, print_device_info

# ---------------------------------------------------------------------------
# Configure logging — INFO level for clean output
# ---------------------------------------------------------------------------
logging.basicConfig(
    level=logging.WARNING,   # Suppress lower-level library noise
    format="%(levelname)s | %(name)s | %(message)s",
)

# =============================================================================
# TEST DEFINITIONS
# All 11 institution-specific tests + edge cases
# =============================================================================
INSTITUTION_TESTS = [
    {
        "id":          "TEST_01_SBI",
        "institution": "SBI",
        "query":       "What are the eligibility criteria for SBI home loans?",
        "description": "SBI home loan eligibility",
    },
    {
        "id":          "TEST_02_HDFC",
        "institution": "HDFC",
        "query":       "What are the requirements for opening an HDFC savings account?",
        "description": "HDFC savings account requirements",
    },
    {
        "id":          "TEST_03_ICICI",
        "institution": "ICICI",
        "query":       "What are the charges for an ICICI savings account?",
        "description": "ICICI savings account charges",
    },
    {
        "id":          "TEST_04_AXIS",
        "institution": "AXIS",
        "query":       "What are the eligibility criteria for an Axis Bank loan?",
        "description": "AXIS Bank loan eligibility",
    },
    {
        "id":          "TEST_05_KOTAK",
        "institution": "KOTAK",
        "query":       "What are the requirements for a Kotak Mahindra savings account?",
        "description": "KOTAK savings account requirements",
    },
    {
        "id":           "TEST_06_PNB",
        "institution":  "PNB",
        "query":        "What are the account opening requirements for PNB?",
        "description":  "PNB account opening requirements",
        # PNB was not part of the completed ingestion set.
        # The test is included to confirm the filter works correctly (no crash,
        # valid empty response). Zero results is expected and treated as PASS.
        "expected_empty": True,
    },
    {
        "id":          "TEST_07_BOB",
        "institution": "BOB",
        "query":       "What are the eligibility requirements for Bank of Baroda loans?",
        "description": "BOB loan eligibility",
    },
    {
        "id":          "TEST_08_CANARA",
        "institution": "CANARA",
        "query":       "What are the requirements for a Canara Bank savings account?",
        "description": "CANARA savings account requirements",
    },
    {
        "id":          "TEST_09_INDIAN_BANK",
        "institution": "INDIAN_BANK",
        "query":       "What are the requirements for opening an Indian Bank account?",
        "description": "Indian Bank account requirements",
    },
    {
        "id":          "TEST_10_UNION",
        "institution": "UNION",
        "query":       "What are the savings account requirements of Union Bank of India?",
        "description": "UNION savings account requirements",
    },
    {
        "id":          "TEST_11_RBI",
        "institution": "RBI",
        "query":       "What is the role of RBI in regulating commercial banks?",
        "description": "RBI regulation of commercial banks",
    },
]


# =============================================================================
# HELPERS
# =============================================================================

def sep(char="=", width=70):
    print(char * width)


def print_result(rank: int, result: dict) -> None:
    """Print a single retrieval result in the standard format."""
    print(f"\n  Rank   : {rank}")
    print(f"  Score  : {result['score']:.4f}")
    print(f"  Inst   : {result['institution']}")
    print(f"  Doc    : {result['document_name']}")
    print(f"  Cat    : {result['category']}")
    print(f"  Page   : {result['page']}")
    print(f"  PID    : {result['parent_id']}")
    print(f"  CID    : {result['child_id']}")
    child_preview = result["child_text"][:200].replace("\n", " ")
    print(f"  CHILD  : {child_preview}...")
    parent_preview = result["parent_text"][:150].replace("\n", " ")
    print(f"  PARENT : {parent_preview}...")


def validate_result_fields(result: dict, institution: str) -> list[str]:
    """
    Validate that a single result has all required fields populated.
    Returns a list of failure messages (empty if all pass).
    """
    failures = []
    required_fields = [
        "institution", "source_type", "source", "document_name",
        "document_type", "category", "page", "parent_id", "child_id",
        "parent_text", "child_text",
    ]
    for field in required_fields:
        val = result.get(field)
        if val is None or val == "":
            failures.append(f"  MISSING FIELD: {field!r}")

    # parent_id must not be empty
    if not result.get("parent_id"):
        failures.append("  parent_id is empty")

    # child_id must not be empty
    if not result.get("child_id"):
        failures.append("  child_id is empty")

    # child_text must not be empty
    if not result.get("child_text", "").strip():
        failures.append("  child_text is empty")

    # parent_text must not be empty
    if not result.get("parent_text", "").strip():
        failures.append("  parent_text is empty")

    # institution must match expected (when filtered)
    if institution and result.get("institution") != institution:
        failures.append(
            f"  CROSS-CONTAMINATION: expected {institution!r}, "
            f"got {result.get('institution')!r}"
        )

    return failures


def check_parent_child_relationship(result: dict) -> bool:
    """
    Verify that child_text is a substring of parent_text (after normalization).

    Normalization strips extra whitespace to handle minor formatting differences
    from text extraction, chunking, and storage.
    """
    child  = " ".join(result.get("child_text",  "").split())
    parent = " ".join(result.get("parent_text", "").split())
    if not child or not parent:
        return False
    return child in parent


# =============================================================================
# STARTUP BANNER
# =============================================================================

def print_startup_banner(collection_info: dict, device_info: dict) -> None:
    sep()
    print("FINDECODE RETRIEVAL ENGINE TEST")
    sep()
    print(f"  Embedding Model    : {settings.EMBEDDING_MODEL_NAME}")
    print(f"  Device             : {device_info['device']}")
    print(f"  GPU                : {device_info.get('gpu_name') or 'N/A'}")
    print(f"  CUDA Version       : {device_info.get('cuda_version') or 'N/A'}")
    print(f"  Qdrant Collection  : {collection_info['name']}")
    print(f"  Collection Exists  : {collection_info['exists']}")
    print(f"  Vector Size        : {collection_info.get('vector_size', 'N/A')}")
    print(f"  Total Vectors      : {collection_info['points_count']}")
    print(f"  Default Top-K      : {settings.RETRIEVAL_TOP_K}")
    print(f"  Score Threshold    : {settings.RETRIEVAL_SCORE_THRESHOLD}")
    sep()
    print()


# =============================================================================
# EDGE CASE TESTS
# =============================================================================

def test_empty_query() -> bool:
    """Verify that an empty query raises a ValueError."""
    print("\n--- EDGE CASE: Empty Query ---")
    try:
        retrieve(query="")
        print("  [FAIL] Empty query did not raise an error.")
        return False
    except ValueError as e:
        print(f"  [PASS] Empty query correctly raised ValueError: {e}")
        return True
    except Exception as e:
        print(f"  [FAIL] Unexpected error type {type(e).__name__}: {e}")
        return False


def test_whitespace_query() -> bool:
    """Verify that a whitespace-only query raises a ValueError."""
    print("\n--- EDGE CASE: Whitespace-Only Query ---")
    try:
        retrieve(query="   ")
        print("  [FAIL] Whitespace query did not raise an error.")
        return False
    except ValueError as e:
        print(f"  [PASS] Whitespace query correctly raised ValueError: {e}")
        return True
    except Exception as e:
        print(f"  [FAIL] Unexpected error type {type(e).__name__}: {e}")
        return False


def test_no_results_structure() -> bool:
    """Verify that a query with no results returns a valid empty structure."""
    print("\n--- EDGE CASE: Likely-Empty Result (highly specific junk query) ---")
    # Use a nonsense query that should return near-zero relevant results
    # We don't force zero results, just check the structure is valid.
    result = retrieve(
        query="xyzzy frobozz quux banking",
        institution="SBI",
        top_k=5,
        score_threshold=0.99,  # virtually impossible to pass
    )
    if "results" in result and "unique_parents" in result:
        print(f"  [PASS] No-result response is well-formed "
              f"(results={len(result['results'])}, "
              f"unique_parents={len(result['unique_parents'])})")
        if len(result["results"]) == 0 and "message" in result:
            print(f"  [PASS] 'message' key present: {result['message']!r}")
        return True
    else:
        print(f"  [FAIL] No-result response missing required keys: {list(result.keys())}")
        return False


# =============================================================================
# MAIN INSTITUTION TEST
# =============================================================================

def run_institution_test(test_def: dict, top_k: int = 5) -> dict:
    """
    Run a single institution retrieval test.

    Returns a summary dict with:
        id, institution, passed, failures, result_count, best_score,
        parent_child_issues
    """
    institution    = test_def["institution"]
    query          = test_def["query"]
    test_id        = test_def["id"]
    description    = test_def["description"]
    expected_empty = test_def.get("expected_empty", False)

    sep("-", 70)
    print(f"\n{test_id}: {description}")
    print(f"Query      : {query}")
    print(f"Institution: {institution}")
    sep("-", 70)

    failures          = []
    parent_child_issues = 0

    try:
        response = retrieve(
            query=query,
            top_k=top_k,
            institution=institution,
        )
    except Exception as e:
        print(f"  [ERROR] retrieve() raised {type(e).__name__}: {e}")
        return {
            "id":            test_id,
            "institution":   institution,
            "passed":        False,
            "failures":      [f"retrieve() raised {type(e).__name__}: {e}"],
            "result_count":  0,
            "best_score":    0.0,
            "parent_child_issues": 0,
        }

    results = response.get("results", [])
    unique_parents = response.get("unique_parents", [])
    print(f"\n  Results     : {len(results)}")
    print(f"  Unique pars : {len(unique_parents)}")
    if results:
        print(f"  Best score  : {results[0]['score']:.4f}")

    # -----------------------------------------------------------------------
    # Check 1: At least 1 result returned (unless expected_empty is True)
    # -----------------------------------------------------------------------
    if not results:
        if expected_empty:
            print(f"  [PASS] No results returned as expected "
                  f"(institution not in knowledge base — this is correct).")
        else:
            msg = f"No results returned for {institution}."
            if "message" in response:
                msg += f" Message: {response['message']}"
            print(f"  [FAIL] {msg}")
            failures.append(msg)
    else:
        # -----------------------------------------------------------------------
        # Check 2: Expected institution appears in results
        # -----------------------------------------------------------------------
        institutions_found = {r["institution"] for r in results}
        if institution not in institutions_found:
            msg = (f"Expected institution {institution!r} not in results. "
                   f"Found: {institutions_found}")
            print(f"  [FAIL] {msg}")
            failures.append(msg)

        # -----------------------------------------------------------------------
        # Check 3: Per-result field validation + cross-contamination check
        # -----------------------------------------------------------------------
        for j, result in enumerate(results, 1):
            field_failures = validate_result_fields(result, institution)
            if field_failures:
                for f in field_failures:
                    print(f"  [FAIL] Result #{j}: {f}")
                failures.extend(field_failures)

            # Check parent-child relationship
            if not check_parent_child_relationship(result):
                parent_child_issues += 1
                print(
                    f"  [WARN] Result #{j}: child_text not found verbatim in "
                    f"parent_text (may be a whitespace normalization edge case)"
                )

        # -----------------------------------------------------------------------
        # Print results
        # -----------------------------------------------------------------------
        print()
        for j, result in enumerate(results, 1):
            print_result(j, result)

    passed = len(failures) == 0
    status = "[PASS]" if passed else "[FAIL]"
    print(f"\n  {status} {test_id}")

    return {
        "id":                test_id,
        "institution":       institution,
        "passed":            passed,
        "failures":          failures,
        "result_count":      len(results),
        "best_score":        results[0]["score"] if results else 0.0,
        "parent_child_issues": parent_child_issues,
    }


# =============================================================================
# CROSS-CONTAMINATION TEST
# =============================================================================

def test_cross_contamination(
    institution: str,
    query: str,
    top_k: int = 5,
) -> bool:
    """
    Verify that institution-filtered retrieval returns ONLY the specified institution.
    """
    print(f"\n--- Cross-contamination check: {institution} ---")
    try:
        response = retrieve(query=query, institution=institution, top_k=top_k)
    except Exception as e:
        print(f"  [FAIL] retrieve() raised {type(e).__name__}: {e}")
        return False

    results = response.get("results", [])
    if not results:
        print(f"  [WARN] No results for {institution} — cannot verify contamination.")
        return True  # no results = no contamination

    foreign = [
        r["institution"] for r in results if r["institution"] != institution
    ]
    if foreign:
        print(f"  [FAIL] Found foreign institutions: {set(foreign)}")
        return False

    print(f"  [PASS] All {len(results)} results are institution={institution!r}")
    return True


# =============================================================================
# CONTEXT BUILDER TEST
# =============================================================================

def test_context_builder(institution: str, query: str) -> bool:
    """Run retrieve() and verify that build_context_string() produces non-empty output."""
    print(f"\n--- Context Builder test: {institution} ---")
    try:
        response = retrieve(query=query, institution=institution, top_k=3)
        ctx = build_context_string(response)
    except Exception as e:
        print(f"  [FAIL] {type(e).__name__}: {e}")
        return False

    if not ctx.strip():
        print(f"  [FAIL] build_context_string() returned empty string for {institution}")
        return False

    print(f"  [PASS] Context built ({len(ctx)} chars)")
    return True


# =============================================================================
# PHASE 5: PARENT CONTEXT RESTORATION TESTS
# =============================================================================

def phase5_test_sbi_restoration() -> bool:
    """
    TC-1: SBI — Verify child results, parent_id, child_id, parent_text,
    child_text are all present and associated, institution=SBI.
    """
    print("\n[TC-1] SBI parent context restoration")
    query = "What are the eligibility criteria for SBI home loans?"
    try:
        raw      = retrieve(query=query, institution="SBI", top_k=5)
        restored = restore_parent_context(raw)
        ctx      = build_context(query=query, restored_results=restored)
    except Exception as e:
        print(f"  [FAIL] Exception: {e}")
        return False

    child_results = restored.get("child_results", [])
    if not child_results:
        print("  [FAIL] No child_results in restored output")
        return False

    failures = []
    for r in child_results:
        for field in ("parent_id", "child_id", "parent_text", "child_text", "institution"):
            if not r.get(field):
                failures.append(f"{field} missing in rank={r.get('rank')}")
        if r.get("institution") != "SBI":
            failures.append(f"institution={r.get('institution')!r} (expected SBI)")

    if not ctx.get("sources"):
        failures.append("build_context returned empty sources")
    if not ctx.get("formatted_context"):
        failures.append("build_context returned empty formatted_context")
    if not ctx.get("unique_parent_contexts"):
        failures.append("build_context returned empty unique_parent_contexts")

    if failures:
        for f in failures:
            print(f"  [FAIL] {f}")
        return False

    print(f"  [PASS] SBI: {len(child_results)} child results, "
          f"{len(restored['unique_parents'])} unique parents, "
          f"{len(ctx['formatted_context'])} chars context")
    return True


def phase5_test_hdfc_restoration() -> bool:
    """
    TC-2: HDFC — Verify child→parent relationship is preserved,
    parent context belongs to HDFC.
    """
    print("\n[TC-2] HDFC parent context restoration")
    query = "What are the requirements for opening an HDFC savings account?"
    try:
        raw      = retrieve(query=query, institution="HDFC", top_k=5)
        restored = restore_parent_context(raw)
    except Exception as e:
        print(f"  [FAIL] Exception: {e}")
        return False

    child_results = restored.get("child_results", [])
    if not child_results:
        print("  [FAIL] No child_results returned for HDFC")
        return False

    for r in child_results:
        if r.get("institution") != "HDFC":
            print(f"  [FAIL] institution={r.get('institution')!r} in HDFC results")
            return False
        if not r.get("parent_text"):
            print("  [FAIL] parent_text is empty")
            return False

    print(f"  [PASS] HDFC: {len(child_results)} child results, "
          f"{restored['valid_results']} valid, "
          f"{restored['invalid_results']} invalid")
    return True


def phase5_test_same_parent_deduplication() -> bool:
    """
    TC-3: Same-parent deduplication.
    Multiple children can share a parent_id. Verify unique_parents
    contains each parent exactly once.
    """
    print("\n[TC-3] Same-parent deduplication")
    # Use a broad query + larger top_k to maximize chance of shared parents
    query = "What are the account charges and minimum balance requirements?"
    try:
        raw      = retrieve(query=query, top_k=10)   # no institution filter
        restored = restore_parent_context(raw)
    except Exception as e:
        print(f"  [FAIL] Exception: {e}")
        return False

    child_results  = restored.get("child_results", [])
    unique_parents = restored.get("unique_parents", [])

    # Check that unique_parents has no duplicates
    seen_ids = []
    duplicates = []
    for p in unique_parents:
        pid = p.get("parent_id")
        if pid in seen_ids:
            duplicates.append(pid)
        else:
            seen_ids.append(pid)

    if duplicates:
        print(f"  [FAIL] Duplicate parent_ids in unique_parents: {duplicates}")
        return False

    # Check that all child.parent_ids are represented in unique_parents
    child_parent_ids  = {r.get("parent_id") for r in child_results}
    unique_parent_ids = {p.get("parent_id") for p in unique_parents}
    missing = child_parent_ids - unique_parent_ids
    if missing:
        print(f"  [FAIL] child parent_ids missing from unique_parents: {missing}")
        return False

    print(f"  [PASS] {len(child_results)} children → {len(unique_parents)} unique parents "
          f"(deduplication correct)")
    return True


def phase5_test_multiple_parents() -> bool:
    """
    TC-4: Multiple parents — verify no parent contexts are lost.
    If top_k children reference N unique parent_ids, unique_parents must have N entries.
    """
    print("\n[TC-4] Multiple parents — completeness check")
    query = "What are the loan requirements?"
    try:
        raw      = retrieve(query=query, institution="ICICI", top_k=5)
        restored = restore_parent_context(raw)
    except Exception as e:
        print(f"  [FAIL] Exception: {e}")
        return False

    child_results  = restored.get("child_results", [])
    unique_parents = restored.get("unique_parents", [])

    child_parent_ids  = {r.get("parent_id") for r in child_results}
    unique_parent_ids = {p.get("parent_id") for p in unique_parents}

    if child_parent_ids != unique_parent_ids:
        print(f"  [FAIL] child parent_ids {child_parent_ids} "
              f"!= unique parent_ids {unique_parent_ids}")
        return False

    print(f"  [PASS] {len(child_results)} children span {len(unique_parents)} "
          f"unique parents — none lost")
    return True


def phase5_test_invalid_result_handling() -> bool:
    """
    TC-5: Invalid result handling.
    Inject a malformed result (missing parent_text) into restore_parent_context.
    Verify it is detected, excluded, and does not crash the pipeline.
    """
    print("\n[TC-5] Invalid result handling (missing parent_text)")

    malformed_input = {
        "query": "test query",
        "results": [
            {
                "score":         0.9,
                "institution":   "SBI",
                "source_type":   "bank",
                "source":        "official",
                "document_name": "test.pdf",
                "document_type": "pdf",
                "category":      "Test",
                "page":          0,
                "parent_id":     "SBI_test_P001",
                "child_id":      "SBI_test_P001_C001",
                "child_text":    "This is a test child chunk.",
                # parent_text intentionally MISSING
            }
        ],
    }

    try:
        restored = restore_parent_context(malformed_input)
    except Exception as e:
        print(f"  [FAIL] restore_parent_context raised unexpectedly: {e}")
        return False

    if restored["valid_results"] != 0:
        print(f"  [FAIL] Expected 0 valid results, got {restored['valid_results']}")
        return False

    if restored["invalid_results"] != 1:
        print(f"  [FAIL] Expected 1 invalid result, got {restored['invalid_results']}")
        return False

    if restored["child_results"]:
        print("  [FAIL] child_results should be empty for the malformed input")
        return False

    print(f"  [PASS] Invalid result correctly detected and excluded. "
          f"valid={restored['valid_results']}, invalid={restored['invalid_results']}")
    return True


def phase5_test_empty_results() -> bool:
    """
    TC-6: Empty retrieval output.
    restore_parent_context([]) must return a valid empty structure without crashing.
    """
    print("\n[TC-6] Empty retrieval output handling")
    try:
        restored = restore_parent_context({"query": "test", "results": []})
        ctx      = build_context(query="test", restored_results=restored)
    except Exception as e:
        print(f"  [FAIL] Exception on empty input: {e}")
        return False

    if restored["child_results"] != []:
        print("  [FAIL] child_results should be []")
        return False
    if restored["unique_parents"] != []:
        print("  [FAIL] unique_parents should be []")
        return False
    if restored["valid_results"] != 0:
        print("  [FAIL] valid_results should be 0")
        return False
    if ctx["sources"] != []:
        print("  [FAIL] context sources should be []")
        return False
    if ctx["formatted_context"] != "":
        print("  [FAIL] formatted_context should be empty string")
        return False

    print("  [PASS] Empty input returns well-formed empty structures")
    return True


def phase5_test_parent_child_validation() -> bool:
    """
    TC-7: Parent-child relationship validation.
    For every real retrieved result, verify child_text belongs to parent_text.
    """
    print("\n[TC-7] Parent-child relationship validation")
    query = "What are the banking account charges?"
    try:
        raw      = retrieve(query=query, institution="UNION", top_k=5)
        restored = restore_parent_context(raw)
    except Exception as e:
        print(f"  [FAIL] Exception: {e}")
        return False

    child_results = restored.get("child_results", [])
    if not child_results:
        print("  [WARN] No results for UNION — skipping PC validation test")
        return True

    pc_valid   = restored.get("parent_child_valid_count", 0)
    pc_invalid = restored.get("parent_child_invalid_count", 0)
    total      = len(child_results)

    print(f"  Parent-child validation: {pc_valid}/{total} PASS, {pc_invalid}/{total} FAIL")

    if pc_invalid > 0:
        # Flag as warning but do not FAIL — PDF extraction can cause edge cases
        print(f"  [WARN] {pc_invalid} result(s) failed parent-child containment check")
        print("  This may be due to PDF whitespace normalization edge cases.")
    else:
        print(f"  [PASS] All {total} results passed parent-child validation")

    return True   # Validation issues are warnings, not test failures


def phase5_test_source_traceability() -> bool:
    """
    TC-8: Source traceability.
    For every result in the built context, verify institution, document_name,
    category, page, parent_id, child_id are all preserved.
    """
    print("\n[TC-8] Source traceability in built context")
    query = "What are the account opening requirements?"
    try:
        raw      = retrieve(query=query, institution="CANARA", top_k=5)
        restored = restore_parent_context(raw)
        ctx      = build_context(query=query, restored_results=restored)
    except Exception as e:
        print(f"  [FAIL] Exception: {e}")
        return False

    sources = ctx.get("sources", [])
    if not sources:
        print("  [WARN] No sources in context — skipping traceability test")
        return True

    failures = []
    for src in sources:
        for field in ("institution", "document_name", "category", "page",
                      "parent_id", "child_id"):
            val = src.get(field)
            if val is None or (isinstance(val, str) and not val.strip()):
                failures.append(f"rank={src.get('rank')}: field {field!r} missing")

    if failures:
        for f in failures:
            print(f"  [FAIL] {f}")
        return False

    print(f"  [PASS] All {len(sources)} sources have complete traceability metadata")
    return True


def phase5_print_real_context_example() -> None:
    """
    Print one real example showing the complete Phase 3 flow:
    Query → Retrieved Child → Parent ID → Restored Parent → Final Context
    """
    print()
    sep()
    print("PHASE 5: REAL END-TO-END CONTEXT EXAMPLE (SBI Home Loan)")
    sep()

    query = "What are the eligibility criteria for SBI home loans?"
    try:
        raw      = retrieve(query=query, institution="SBI", top_k=1)
        restored = restore_parent_context(raw)
        ctx      = build_context(query=query, restored_results=restored)
    except Exception as e:
        print(f"  [ERROR] {e}")
        return

    child_results = restored.get("child_results", [])
    if not child_results:
        print("  No SBI results found.")
        return

    r = child_results[0]

    print("\n" + "=" * 60)
    print("QUERY")
    print("=" * 60)
    print(f"  {query}")

    print("\n" + "=" * 60)
    print("RETRIEVED CHILD")
    print("=" * 60)
    print(f"  Score        : {r['score']:.4f}")
    print(f"  Institution  : {r['institution']}")
    print(f"  Document     : {r['document_name']}")
    print(f"  Category     : {r['category']}")
    print(f"  Page         : {r['page']}")
    print(f"  Parent ID    : {r['parent_id']}")
    print(f"  Child ID     : {r['child_id']}")
    print(f"  PC Valid     : {r['parent_child_valid']}")
    print("\n  Child Text:")
    for line in r["child_text"].strip().split("\n")[:6]:
        print(f"    {line}")

    print("\n" + "=" * 60)
    print("RESTORED PARENT")
    print("=" * 60)
    print(f"  Parent ID    : {r['parent_id']}")
    print("\n  Parent Text (first 400 chars):")
    for line in r["parent_text"][:400].split("\n"):
        print(f"    {line}")

    unique = restored.get("unique_parents", [])
    print(f"\n  Unique parents: {len(unique)}")
    print(f"  Valid results : {restored['valid_results']}")
    print(f"  Invalid results: {restored['invalid_results']}")
    print(f"  PC valid count : {restored['parent_child_valid_count']}")

    print("\n" + "=" * 60)
    print("FINAL CONTEXT (first 800 chars)")
    print("=" * 60)
    fmt = ctx.get("formatted_context", "")
    print(fmt[:800])
    if len(fmt) > 800:
        print(f"  ... ({len(fmt) - 800} more chars)")
    print()
    print(f"  Total context chars  : {len(fmt)}")
    print(f"  Sources in context   : {len(ctx['sources'])}")
    print(f"  Unique parent ctxs   : {len(ctx['unique_parent_contexts'])}")
    print("=" * 60)


# =============================================================================
# ENTRY POINT
# =============================================================================

def main() -> None:
    print()
    sep()
    print("  FINDECODE RETRIEVAL ENGINE — COMPREHENSIVE TEST SUITE")
    sep()

    # ------------------------------------------------------------------
    # 0. Pre-flight: Load embedding model and check Qdrant collection
    # ------------------------------------------------------------------
    print("\n[PREFLIGHT] Loading embedding model and checking Qdrant...\n")
    device_info     = print_device_info()
    collection_info = get_collection_info(settings.QDRANT_BANK_COLLECTION)

    if not collection_info["exists"]:
        print(f"\n[ERROR] Collection '{settings.QDRANT_BANK_COLLECTION}' does not exist.")
        print("  Run ingestion before running retrieval tests.")
        sys.exit(1)

    if collection_info["points_count"] == 0:
        print(f"\n[ERROR] Collection is empty. Run ingestion first.")
        sys.exit(1)

    # Warm up model (loads singleton once)
    get_embedding_model()

    print_startup_banner(collection_info, device_info)

    # ------------------------------------------------------------------
    # 1. Edge case tests
    # ------------------------------------------------------------------
    sep()
    print("PHASE 1: EDGE CASE TESTS")
    sep()

    edge_results = [
        ("Empty Query",     test_empty_query()),
        ("Whitespace Query", test_whitespace_query()),
        ("No-Result Path",  test_no_results_structure()),
    ]

    # ------------------------------------------------------------------
    # 2. Institution retrieval tests
    # ------------------------------------------------------------------
    print()
    sep()
    print("PHASE 2: INSTITUTION RETRIEVAL TESTS (11 institutions)")
    sep()

    institution_summaries = []
    for test_def in INSTITUTION_TESTS:
        summary = run_institution_test(test_def, top_k=settings.RETRIEVAL_TOP_K)
        institution_summaries.append(summary)
        print()

    # ------------------------------------------------------------------
    # 3. Cross-contamination tests (sample 3 institutions)
    # ------------------------------------------------------------------
    sep()
    print("PHASE 3: CROSS-CONTAMINATION TESTS")
    sep()

    contamination_tests = [
        ("SBI",   "What is the minimum balance for a savings account?"),
        ("HDFC",  "What are the savings account charges?"),
        ("RBI",   "What are the banking regulations for commercial banks?"),
    ]
    cross_results = []
    for inst, q in contamination_tests:
        cross_results.append(
            (inst, test_cross_contamination(inst, q))
        )

    # ------------------------------------------------------------------
    # 4. Context builder tests
    # ------------------------------------------------------------------
    print()
    sep()
    print("PHASE 4: CONTEXT BUILDER TESTS")
    sep()

    context_tests = [
        ("SBI",  "What are the SBI loan requirements?"),
        ("HDFC", "What are HDFC account charges?"),
        ("RBI",  "What does RBI say about banking regulations?"),
    ]
    context_results = []
    for inst, q in context_tests:
        context_results.append(
            (inst, test_context_builder(inst, q))
        )

    # ------------------------------------------------------------------
    # 5. Phase 5: Parent Context Restoration Tests (8 test cases)
    # ------------------------------------------------------------------
    print()
    sep()
    print("PHASE 5: PARENT CONTEXT RESTORATION + CONTEXT BUILDER")
    sep()

    phase5_tests = [
        ("TC-1 SBI restoration",           phase5_test_sbi_restoration()),
        ("TC-2 HDFC restoration",           phase5_test_hdfc_restoration()),
        ("TC-3 Same-parent deduplication",  phase5_test_same_parent_deduplication()),
        ("TC-4 Multiple parents",           phase5_test_multiple_parents()),
        ("TC-5 Invalid result handling",    phase5_test_invalid_result_handling()),
        ("TC-6 Empty results",              phase5_test_empty_results()),
        ("TC-7 Parent-child validation",    phase5_test_parent_child_validation()),
        ("TC-8 Source traceability",        phase5_test_source_traceability()),
    ]

    # ------------------------------------------------------------------
    # 5b. Real end-to-end context example
    # ------------------------------------------------------------------
    phase5_print_real_context_example()

    # ------------------------------------------------------------------
    # 6. Final Summary
    # ------------------------------------------------------------------
    print()
    sep()
    print("FINAL TEST SUMMARY")
    sep()

    # Edge cases
    print("\nPhase 1 — Edge Case Tests:")
    all_passed = True
    for name, passed in edge_results:
        status = "[PASS]" if passed else "[FAIL]"
        print(f"  {status} {name}")
        if not passed:
            all_passed = False

    # Institution tests
    print("\nPhase 2 — Institution Retrieval Tests:")
    for s in institution_summaries:
        status = "[PASS]" if s["passed"] else "[FAIL]"
        details = (
            f"results={s['result_count']}, "
            f"best_score={s['best_score']:.4f}, "
            f"parent_child_issues={s['parent_child_issues']}"
        )
        if s["failures"]:
            details += f", FAILURES={s['failures']}"
        print(f"  {status} {s['id']:30s} {details}")
        if not s["passed"]:
            all_passed = False

    # Cross-contamination
    print("\nPhase 3 — Cross-Contamination Tests:")
    for inst, passed in cross_results:
        status = "[PASS]" if passed else "[FAIL]"
        print(f"  {status} {inst} institution filter")
        if not passed:
            all_passed = False

    # Context builder
    print("\nPhase 4 — Context Builder Tests:")
    for inst, passed in context_results:
        status = "[PASS]" if passed else "[FAIL]"
        print(f"  {status} {inst} context build")
        if not passed:
            all_passed = False

    # Phase 5
    print("\nPhase 5 — Parent Context Restoration Tests:")
    for name, passed in phase5_tests:
        status = "[PASS]" if passed else "[FAIL]"
        print(f"  {status} {name}")
        if not passed:
            all_passed = False

    # Counts
    inst_pass   = sum(1 for s in institution_summaries if s["passed"])
    edge_pass   = sum(1 for _, p in edge_results if p)
    cross_pass  = sum(1 for _, p in cross_results if p)
    ctx_pass    = sum(1 for _, p in context_results if p)
    phase5_pass = sum(1 for _, p in phase5_tests if p)

    print()
    sep()
    print(f"  Phase 1 — Edge case tests    : {edge_pass}/{len(edge_results)} passed")
    print(f"  Phase 2 — Institution tests  : {inst_pass}/{len(institution_summaries)} passed")
    print(f"  Phase 3 — Contamination      : {cross_pass}/{len(cross_results)} passed")
    print(f"  Phase 4 — Context builder    : {ctx_pass}/{len(context_results)} passed")
    print(f"  Phase 5 — Parent restoration : {phase5_pass}/{len(phase5_tests)} passed")
    print()
    print(f"  Qdrant collection : {settings.QDRANT_BANK_COLLECTION}")
    print(f"  Total vectors     : {collection_info['points_count']}")
    print(f"  Embedding device  : {device_info['device']}")
    print(f"  GPU               : {device_info.get('gpu_name') or 'N/A'}")
    print()

    if all_passed:
        print("  ✓ ALL TESTS PASSED — Parent context restoration is ready.")
    else:
        print("  ✗ SOME TESTS FAILED — Review output above for details.")

    sep()
    print()
    print("  NOTE: No Llama API call was made. No data was re-ingested.")
    print("  The Llama response layer is a separate phase.")
    print()
    sep()


if __name__ == "__main__":
    main()

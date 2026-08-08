# =============================================================================
# FinDecode - Metadata Filter
# =============================================================================
# This module constructs Qdrant metadata filters for institution-aware
# retrieval. Filters are applied INSIDE the Qdrant similarity search to
# narrow results using stored payload fields.
#
# Supported filter fields (matching the stored metadata schema):
#   - institution   : e.g., "SBI", "HDFC", "ICICI", "AXIS", "KOTAK",
#                           "BOB", "CANARA", "INDIAN_BANK", "UNION", "RBI"
#   - source_type   : "bank" or "regulator"
#   - source        : "official"
#   - document_name : Filename of the source PDF
#   - document_type : "pdf"
#   - category      : Detected category or "Unknown"
#
# Usage:
#   from backend.rag.metadata_filter import build_filter
#   f = build_filter(institution="SBI", category="Home Loan")
#   results = search_vectors(..., query_filter=f)
#
# Dependencies:
#   - qdrant_client.models : Filter, FieldCondition, MatchValue
# =============================================================================

import logging
from typing import Optional

from qdrant_client.models import FieldCondition, Filter, MatchValue

logger = logging.getLogger(__name__)


def build_filter(
    institution: Optional[str] = None,
    source_type: Optional[str] = None,
    source: Optional[str] = None,
    document_name: Optional[str] = None,
    document_type: Optional[str] = None,
    category: Optional[str] = None,
) -> Optional[Filter]:
    """
    Build a Qdrant Filter object from optional metadata field conditions.

    Only non-None values are included in the filter. If all arguments are
    None, returns None (no filtering — search the full collection).

    Args:
        institution   : Canonical institution code (e.g., "SBI", "HDFC").
        source_type   : "bank" or "regulator".
        source        : "official".
        document_name : Exact filename of a specific PDF document.
        document_type : "pdf".
        category      : Document category (e.g., "Home Loan", "KYC").

    Returns:
        A Qdrant Filter object, or None if no filters are specified.

    Examples:
        >>> build_filter(institution="SBI")
        Filter(must=[FieldCondition(key='institution', match=MatchValue(value='SBI'))])

        >>> build_filter()
        None
    """
    conditions = []

    # ------------------------------------------------------------------
    # Build individual FieldConditions for each non-None filter argument.
    # Each condition maps to the exact field name in the stored payload.
    # ------------------------------------------------------------------
    if institution is not None:
        conditions.append(
            FieldCondition(key="institution", match=MatchValue(value=institution))
        )
        logger.debug("Adding institution filter: %s", institution)

    if source_type is not None:
        conditions.append(
            FieldCondition(key="source_type", match=MatchValue(value=source_type))
        )
        logger.debug("Adding source_type filter: %s", source_type)

    if source is not None:
        conditions.append(
            FieldCondition(key="source", match=MatchValue(value=source))
        )
        logger.debug("Adding source filter: %s", source)

    if document_name is not None:
        conditions.append(
            FieldCondition(key="document_name", match=MatchValue(value=document_name))
        )
        logger.debug("Adding document_name filter: %s", document_name)

    if document_type is not None:
        conditions.append(
            FieldCondition(key="document_type", match=MatchValue(value=document_type))
        )
        logger.debug("Adding document_type filter: %s", document_type)

    if category is not None:
        conditions.append(
            FieldCondition(key="category", match=MatchValue(value=category))
        )
        logger.debug("Adding category filter: %s", category)

    # ------------------------------------------------------------------
    # If no conditions, return None (unrestricted search).
    # ------------------------------------------------------------------
    if not conditions:
        return None

    return Filter(must=conditions)


def build_multi_institution_filter(institutions: list[str]) -> Optional[Filter]:
    """
    Build a Qdrant Filter that matches ANY of the given institutions.

    Useful for comparison queries (e.g., "Compare SBI and HDFC savings").

    Args:
        institutions: List of canonical institution codes (e.g., ["SBI", "HDFC"]).

    Returns:
        A Qdrant Filter with a 'should' (OR) clause, or None if the list is empty.

    Examples:
        >>> build_multi_institution_filter(["SBI", "HDFC"])
        # Returns filter matching institution=SBI OR institution=HDFC
    """
    if not institutions:
        return None

    if len(institutions) == 1:
        return build_filter(institution=institutions[0])

    should_conditions = [
        FieldCondition(key="institution", match=MatchValue(value=inst))
        for inst in institutions
    ]
    return Filter(should=should_conditions)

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
#                     (one value, or several combined with OR via MatchAny)
#   - source_type   : "bank" or "regulator"
#   - source        : "official"
#   - document_name : Filename of the source PDF
#   - document_type : "pdf"
#   - category      : Detected category or "Unknown" (unreliable in the
#                     current corpus; the chat path does not filter on it)
#
# All conditions are combined with AND in a single Filter(must=[...]).
#
# Usage:
#   from backend.rag.metadata_filter import build_filter
#   f = build_filter(institutions=["SBI", "RBI"], document_name="fees.pdf")
#   results = search_vectors(..., query_filter=f)
#
# Dependencies:
#   - qdrant_client.models : Filter, FieldCondition, MatchAny, MatchValue
# =============================================================================

import logging
from typing import Optional

from qdrant_client.models import FieldCondition, Filter, MatchAny, MatchValue

logger = logging.getLogger(__name__)


def build_filter(
    institution: Optional[str] = None,
    source_type: Optional[str] = None,
    source: Optional[str] = None,
    document_name: Optional[str] = None,
    document_type: Optional[str] = None,
    category: Optional[str] = None,
    institutions: Optional[list[str]] = None,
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
        institutions  : Several institution codes; a point matches if its
                        institution is ANY of them (e.g., ["SBI", "RBI"]).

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

    if institutions:
        conditions.append(
            FieldCondition(key="institution", match=MatchAny(any=list(institutions)))
        )
        logger.debug("Adding institutions (any-of) filter: %s", institutions)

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


def build_multi_institution_filter(
    institutions: list[str],
    source_type: Optional[str] = None,
    category: Optional[str] = None,
    document_name: Optional[str] = None,
) -> Optional[Filter]:
    """
    Build a Qdrant Filter that matches ANY of the given institutions,
    AND-ed with any other conditions supplied.

    Useful for comparison queries (e.g., "Compare SBI and HDFC savings").

    Args:
        institutions  : Canonical institution codes (e.g., ["SBI", "HDFC"]).
        source_type   : Optional source_type condition.
        category      : Optional category condition.
        document_name : Optional document_name condition.

    Returns:
        A Qdrant Filter, or None if there is nothing to filter on.

    Examples:
        >>> build_multi_institution_filter(["SBI", "HDFC"])
        # Matches institution in (SBI, HDFC)
    """
    return build_filter(
        institutions=institutions,
        source_type=source_type,
        category=category,
        document_name=document_name,
    )

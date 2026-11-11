"""Qdrant payload filters, applied inside the vector search.

Two filters are used by the app:
  - institutions : a point matches if its "institution" is ANY of the codes
                   (e.g. ["SBI", "RBI"]);
  - document_name: an exact file name (questions about an uploaded PDF).
Both are AND-ed together. No conditions means "search everything" (None).
"""

from qdrant_client.models import FieldCondition, Filter, MatchAny, MatchValue


def build_filter(institutions: list[str] | None = None, document_name: str | None = None) -> Filter | None:
    """Return a Qdrant Filter for the given conditions, or None if there are none."""
    conditions = []
    if institutions:
        conditions.append(FieldCondition(key="institution", match=MatchAny(any=list(institutions))))
    if document_name:
        conditions.append(FieldCondition(key="document_name", match=MatchValue(value=document_name)))
    return Filter(must=conditions) if conditions else None

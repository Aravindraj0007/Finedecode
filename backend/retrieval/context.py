"""Turn reranked search hits into the evidence the answer step uses.

build_context() returns two views of the same hits:
  - "sources": one dict per hit with its metadata, used to verify and show
    citations;
  - "formatted_context": numbered SOURCE blocks the LLM reads, one per parent
    chunk (several hits often share a parent, and repeating it wastes context).

Page convention: ingestion stores 0-based page indexes; everything a person
or the LLM sees uses the 1-based PDF page (display_page). A parent block can
run across pages, so the prompt shows its whole span ("Pages: 4–5").

Pure Python: no search, no LLM.
"""

import logging

from backend.ingestion.pdf_loader import clean_rupee_symbol

logger = logging.getLogger(__name__)

# Upper bound for the formatted context (~3,000 tokens at ~4 chars/token).
DEFAULT_MAX_CHARS = 12_000


def display_page(page: int | str | None) -> int | str | None:
    """Convert a stored 0-based page index into the 1-based page a reader sees."""
    try:
        return int(page) + 1
    except (TypeError, ValueError):
        return page


def _page_line(first: int | str | None, last: int | str | None) -> str:
    """"Page: 4", or "Pages: 4–5" when the parent block runs across pages (1-based)."""
    first, last = display_page(first), display_page(last)
    if last is None or last == first:
        return f"Page: {first}"
    return f"Pages: {first}–{last}"


def build_context(query: str, results: list[dict], max_chars: int = DEFAULT_MAX_CHARS) -> dict:
    """Build {"query", "sources", "formatted_context"} from hits in rank order."""
    sources = [
        {
            "rank": rank,
            "score": result.get("score", 0.0),
            "rerank_score": result.get("rerank_score"),  # None if the reranker was unavailable
            "institution": result.get("institution", ""),
            "source_type": result.get("source_type", ""),
            "source": result.get("source", ""),
            "document_name": result.get("document_name", ""),
            "document_type": result.get("document_type", ""),
            "category": result.get("category", ""),
            "page": result.get("page", 0),  # 0-based child start page, as stored
            "page_end": result.get("page_end", result.get("page", 0)),
            # The parent's span (what the LLM reads). Points ingested before
            # these fields existed fall back to the child's own pages.
            "parent_page": result.get("parent_page", result.get("page", 0)),
            "parent_page_end": result.get("parent_page_end", result.get("page_end", result.get("page", 0))),
            "effective_date": result.get("effective_date"),  # None if unknown
            "parent_id": result.get("parent_id", ""),
            "child_id": result.get("child_id", ""),
            "parent_text": clean_rupee_symbol(result.get("parent_text", "")),
            "child_text": clean_rupee_symbol(result.get("child_text", "")),
        }
        for rank, result in enumerate(results, 1)
    ]
    formatted = _format_sources(sources, max_chars)
    logger.info("[context] %d sources, ~%d chars", len(sources), len(formatted))
    return {"query": query, "sources": sources, "formatted_context": formatted}


def _format_sources(sources: list[dict], max_chars: int) -> str:
    """Numbered SOURCE blocks, one per parent chunk, best-ranked first.

    Only the metadata the model needs to cite is shown (no scores or IDs).
    """
    unique_sources: list[dict] = []
    seen: set = set()
    for source in sources:
        key = source["parent_id"] or (source["institution"], source["document_name"],
                                      source["page"], source["parent_text"])
        if key not in seen:
            seen.add(key)
            unique_sources.append(source)

    blocks: list[str] = []
    total_chars = 0
    for number, source in enumerate(unique_sources, 1):
        lines = [
            f"SOURCE {number}",
            f"Institution: {source['institution'] or 'N/A'}",
            f"Document: {source['document_name'] or 'N/A'}",
            _page_line(source["parent_page"], source["parent_page_end"]),
        ]
        # Lets the model prefer the newer of two conflicting documents.
        if source["effective_date"]:
            lines.append(f"Effective date: {source['effective_date']}")
        block = "\n".join(lines + ["Text:", source["parent_text"].strip()])
        if total_chars + len(block) > max_chars:
            omitted = len(unique_sources) - len(blocks)
            blocks.append(f"[Context truncated: {omitted} additional source(s) omitted]")
            break
        blocks.append(block)
        total_chars += len(block)
    return "\n\n".join(blocks)

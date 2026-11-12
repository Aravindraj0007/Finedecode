# =============================================================================
# FinDecode - Document Chunker (Parent-Child Strategy)
# =============================================================================
# This module splits document text into a two-level parent-child chunk
# hierarchy for embedding and storage in Qdrant.
#
# Parent-Child Chunking Strategy:
#
#   Level 1 — Parent Chunks (coarse-grained)
#     - Larger sections that preserve broader document context.
#     - Stored in the Qdrant payload alongside their children.
#     - NOT embedded as separate vectors.
#     - Default size: 2000 characters, 200 overlap.
#
#   Level 2 — Child Chunks (fine-grained)
#     - Smaller, more precise pieces WITHIN each parent chunk.
#     - Embedded and indexed as vector points in Qdrant.
#     - Each child stores a reference (parent_id) to its parent.
#     - Default size: 500 characters, 50 overlap.
#
# CRITICAL INVARIANT:
#   Children are generated FROM their parent's text only.
#   Every child belongs to exactly one parent.
#   Every child_text is a substring of its parent_text.
#   No child contains content outside its parent.
#
# ID Format:
#   Parent: {INSTITUTION}_{doc_id}_P{NNNN}
#   Child:  {INSTITUTION}_{doc_id}_P{NNNN}_C{NNNN}
#
# Dependencies:
#   - langchain_text_splitters : RecursiveCharacterTextSplitter
#   - config                   : Chunking parameters
# =============================================================================

import bisect
import hashlib
import logging
from dataclasses import dataclass, field

from langchain_text_splitters import RecursiveCharacterTextSplitter

from config import settings

logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Data Classes for type-safe chunk representation
# ---------------------------------------------------------------------------

@dataclass
class ParentChunk:
    """Represents a coarse-grained parent chunk."""
    parent_id: str
    text: str
    metadata: dict = field(default_factory=dict)
    # Character offset of this parent in the joined document text and the
    # page boundaries of that text; used to give children their own page.
    start_index: int = 0
    page_starts: list[int] = field(default_factory=list)
    page_numbers: list[int] = field(default_factory=list)


@dataclass
class ChildChunk:
    """Represents a fine-grained child chunk derived from a parent."""
    child_id: str
    parent_id: str
    child_text: str
    parent_text: str
    metadata: dict = field(default_factory=dict)


def _generate_doc_id(document_name: str) -> str:
    """
    Generate a short, deterministic document identifier from the filename.

    Uses the first 8 characters of an MD5 hash to keep IDs compact
    while remaining unique across documents.

    Args:
        document_name: The filename (e.g., "SBI_charges.pdf").

    Returns:
        An 8-character hex string (e.g., "a1b2c3d4").
    """
    return hashlib.md5(document_name.encode()).hexdigest()[:8]


def _page_at(offset: int, page_starts: list[int], page_numbers: list[int]) -> int:
    """Return the page number containing a character offset of the joined text."""
    # page_starts is sorted; the page is the last one starting at or before offset.
    idx = bisect.bisect_right(page_starts, offset) - 1
    return page_numbers[max(idx, 0)]


def _page_span(
    start: int, length: int, page_starts: list[int], page_numbers: list[int]
) -> tuple[int, int]:
    """Return (page, page_end) for a chunk starting at `start` with `length` chars."""
    end = start + max(length, 1) - 1
    return (
        _page_at(start, page_starts, page_numbers),
        _page_at(end, page_starts, page_numbers),
    )


def create_parent_chunks(
    pages: list[dict],
    institution: str,
    document_name: str,
    chunk_size: int | None = None,
    chunk_overlap: int | None = None,
) -> list[ParentChunk]:
    """
    Split document pages into coarse-grained parent chunks.

    All page texts are concatenated before splitting, so parent chunks
    may span page boundaries.  The character offset where each page starts
    is recorded, so every parent gets "page" (the page it starts on) and
    "page_end" (the page it ends on), both 0-based.

    Args:
        pages         : List of dicts with "text" (str) and "metadata" (dict).
        institution   : The institution code (e.g., "SBI") for ID generation.
        document_name : Filename used for deterministic ID generation.
        chunk_size    : Max characters per parent (default from config).
        chunk_overlap : Overlap between parents (default from config).

    Returns:
        A list of ParentChunk objects.
    """
    chunk_size = chunk_size if chunk_size is not None else settings.PARENT_CHUNK_SIZE
    chunk_overlap = chunk_overlap if chunk_overlap is not None else settings.PARENT_CHUNK_OVERLAP

    # -------------------------------------------------------------------------
    # Concatenate all pages into a single text for splitting, remembering the
    # character offset at which each page starts.
    # -------------------------------------------------------------------------
    separator = "\n\n"
    page_texts: list[str] = []
    page_starts: list[int] = []
    page_numbers: list[int] = []
    offset = 0
    for position, page in enumerate(pages):
        if not page["text"].strip():
            continue
        page_starts.append(offset)
        page_numbers.append(page.get("metadata", {}).get("page", position))
        page_texts.append(page["text"])
        offset += len(page["text"]) + len(separator)
    full_text = separator.join(page_texts)

    if not full_text.strip():
        logger.warning("No text content found for %s — skipping.", document_name)
        return []

    # -------------------------------------------------------------------------
    # Split into parent chunks using RecursiveCharacterTextSplitter
    # -------------------------------------------------------------------------
    splitter = RecursiveCharacterTextSplitter(
        chunk_size=chunk_size,
        chunk_overlap=chunk_overlap,
        separators=["\n\n", "\n", ". ", " ", ""],
        length_function=len,
        add_start_index=True,
    )
    # create_documents searches for each chunk only after the previous one,
    # so repeated text (e.g. headers on every page) gets the right offset.
    parent_docs = splitter.create_documents([full_text])

    # -------------------------------------------------------------------------
    # Build ParentChunk objects with deterministic IDs
    # -------------------------------------------------------------------------
    doc_id = _generate_doc_id(document_name)
    base_metadata = pages[0]["metadata"] if pages else {}

    parent_chunks: list[ParentChunk] = []
    for idx, doc in enumerate(parent_docs):
        parent_id = f"{institution}_{doc_id}_P{idx + 1:04d}"
        start = doc.metadata["start_index"]
        page, page_end = _page_span(
            start, len(doc.page_content), page_starts, page_numbers
        )
        parent_chunks.append(
            ParentChunk(
                parent_id=parent_id,
                text=doc.page_content,
                metadata={**base_metadata, "page": page, "page_end": page_end},
                start_index=start,
                page_starts=page_starts,
                page_numbers=page_numbers,
            )
        )

    logger.info(
        "Created %d parent chunks for %s (size=%d, overlap=%d)",
        len(parent_chunks),
        document_name,
        chunk_size,
        chunk_overlap,
    )

    return parent_chunks


def create_child_chunks(
    parent_chunks: list[ParentChunk],
    child_chunk_size: int | None = None,
    child_chunk_overlap: int | None = None,
) -> list[ChildChunk]:
    """
    Split each parent chunk into fine-grained child chunks.

    CRITICAL: Children are generated FROM their parent's text only.
    The child_splitter is applied to parent_chunk.text, not to the
    original document.  This guarantees every child is a substring
    of its parent.

    Args:
        parent_chunks      : List of ParentChunk objects.
        child_chunk_size   : Max characters per child (default from config).
        child_chunk_overlap: Overlap between children (default from config).

    Returns:
        A list of ChildChunk objects, each linked to its parent via parent_id.
    """
    child_chunk_size = child_chunk_size if child_chunk_size is not None else settings.CHILD_CHUNK_SIZE
    child_chunk_overlap = (
        child_chunk_overlap if child_chunk_overlap is not None else settings.CHILD_CHUNK_OVERLAP
    )

    # -------------------------------------------------------------------------
    # Create the child splitter (applied to EACH parent individually)
    # -------------------------------------------------------------------------
    child_splitter = RecursiveCharacterTextSplitter(
        chunk_size=child_chunk_size,
        chunk_overlap=child_chunk_overlap,
        separators=["\n\n", "\n", ". ", " ", ""],
        length_function=len,
        add_start_index=True,
    )

    all_children: list[ChildChunk] = []

    for parent in parent_chunks:
        # -----------------------------------------------------------------
        # Split THIS parent's text into children
        # -----------------------------------------------------------------
        child_docs = child_splitter.create_documents([parent.text])

        for child_idx, doc in enumerate(child_docs):
            child_id = f"{parent.parent_id}_C{child_idx + 1:04d}"
            metadata = {**parent.metadata}
            # The LLM reads the whole parent, so citation checks need the
            # parent's page span, not only the child's.
            metadata["parent_page"] = parent.metadata.get("page")
            metadata["parent_page_end"] = parent.metadata.get("page_end", parent.metadata.get("page"))

            # A child's page is where the child itself starts, which may be
            # later than its parent's first page.
            if parent.page_starts:
                start = parent.start_index + doc.metadata["start_index"]
                metadata["page"], metadata["page_end"] = _page_span(
                    start, len(doc.page_content),
                    parent.page_starts, parent.page_numbers,
                )

            child = ChildChunk(
                child_id=child_id,
                parent_id=parent.parent_id,
                child_text=doc.page_content,
                parent_text=parent.text,
                metadata=metadata,
            )
            all_children.append(child)

    logger.info(
        "Created %d child chunks from %d parent chunks (size=%d, overlap=%d)",
        len(all_children),
        len(parent_chunks),
        child_chunk_size,
        child_chunk_overlap,
    )

    return all_children


def validate_parent_child(
    parent_chunks: list[ParentChunk],
    child_chunks: list[ChildChunk],
) -> dict:
    """
    Validate the parent-child relationship for correctness.

    Checks performed:
      1. Every child has a parent_id that exists in the parent list.
      2. Every child_text is contained within its parent_text.
      3. Every child belongs to exactly one parent.
      4. No child contains content outside its parent.

    Args:
        parent_chunks: List of ParentChunk objects.
        child_chunks : List of ChildChunk objects.

    Returns:
        A validation report dictionary:
        {
            "parent_count": int,
            "child_count": int,
            "valid_relationships": int,
            "invalid_relationships": int,
            "errors": list[str],
            "is_valid": bool
        }
    """
    # Build a lookup of parent_id → parent_text for validation
    parent_lookup: dict[str, str] = {
        p.parent_id: p.text for p in parent_chunks
    }

    valid_count = 0
    invalid_count = 0
    errors: list[str] = []

    for child in child_chunks:
        # Check 1: Does the parent_id exist?
        if child.parent_id not in parent_lookup:
            invalid_count += 1
            errors.append(
                f"Child {child.child_id}: parent_id '{child.parent_id}' "
                f"does not exist in the parent list."
            )
            continue

        # Check 2: Is child_text a substring of its parent_text?
        actual_parent_text = parent_lookup[child.parent_id]
        if child.child_text not in actual_parent_text:
            invalid_count += 1
            errors.append(
                f"Child {child.child_id}: child_text is NOT a substring "
                f"of parent {child.parent_id}. "
                f"Child starts with: '{child.child_text[:50]}...'"
            )
            continue

        # Check 3: Is the stored parent_text the correct one?
        if child.parent_text != actual_parent_text:
            invalid_count += 1
            errors.append(
                f"Child {child.child_id}: stored parent_text does not "
                f"match the actual parent {child.parent_id}."
            )
            continue

        # All checks passed for this child
        valid_count += 1

    report = {
        "parent_count": len(parent_chunks),
        "child_count": len(child_chunks),
        "valid_relationships": valid_count,
        "invalid_relationships": invalid_count,
        "errors": errors,
        "is_valid": invalid_count == 0,
    }

    if report["is_valid"]:
        logger.info(
            "Parent-child validation PASSED: %d parents, %d children, "
            "all relationships valid.",
            report["parent_count"],
            report["child_count"],
        )
    else:
        logger.error(
            "Parent-child validation FAILED: %d invalid out of %d children.",
            invalid_count,
            len(child_chunks),
        )
        for error in errors[:10]:  # Log first 10 errors
            logger.error("  → %s", error)

    return report

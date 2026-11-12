"""Page tracking in the parent-child chunker, using a fake 3-page document."""

import unittest

from backend.ingestion.chunker import (
    create_child_chunks,
    create_parent_chunks,
    validate_parent_child,
)


def _page(number: int, word: str, repeats: int = 40) -> dict:
    # Each page uses a distinct word so we can tell which page a chunk came from.
    text = f"{word}-header\n" +" ".join(f"{word}{i}" for i in range(repeats))
    return {"text": text, "metadata": {"institution": "SBI", "page": number}}


PAGE_WORDS = {0: "alpha", 1: "beta", 2: "gamma"}


def _pages() -> list[dict]:
    return [_page(n, w) for n, w in PAGE_WORDS.items()]


def _expected_page(text: str) -> int:
    # The first page-specific word in the chunk tells us where it starts.
    first_hits = [(text.find(w), n) for n, w in PAGE_WORDS.items() if w in text]
    return min(first_hits)[1]


class ChunkerPageTests(unittest.TestCase):
    def setUp(self) -> None:
        self.parents = create_parent_chunks(
            _pages(), "SBI", "fake.pdf", chunk_size=700, chunk_overlap=30
        )
        self.children = create_child_chunks(
            self.parents, child_chunk_size=80, child_chunk_overlap=10
        )

    def test_parents_cover_all_three_pages(self) -> None:
        # With chunk_size=700 the first parent spans pages 1-2 and the last is page 3.
        spans = [(p.metadata["page"], p.metadata["page_end"]) for p in self.parents]
        self.assertEqual(spans[0], (0, 1))
        self.assertEqual(spans[-1], (2, 2))

    def test_parent_page_and_page_end_match_content(self) -> None:
        for parent in self.parents:
            self.assertEqual(parent.metadata["page"], _expected_page(parent.text))
            last_page = max(n for n, w in PAGE_WORDS.items() if w in parent.text)
            self.assertEqual(parent.metadata["page_end"], last_page)
            self.assertLessEqual(parent.metadata["page"], parent.metadata["page_end"])

    def test_children_get_their_own_start_page(self) -> None:
        for child in self.children:
            self.assertEqual(child.metadata["page"], _expected_page(child.child_text))
        # Children on pages 2 and 3 (0-based 1 and 2) exist.
        self.assertTrue(any(c.metadata["page"] == 1 for c in self.children))
        self.assertTrue(any(c.metadata["page"] == 2 for c in self.children))

    def test_child_page_can_differ_from_parent_page(self) -> None:
        differing = [
            c for c in self.children
            if c.metadata["page"] != next(
                p for p in self.parents if p.parent_id == c.parent_id
            ).metadata["page"]
        ]
        self.assertTrue(differing, "expected some child to start on a later page than its parent")

    def test_children_carry_their_parent_page_span(self) -> None:
        parents = {p.parent_id: p for p in self.parents}
        for child in self.children:
            parent = parents[child.parent_id]
            self.assertEqual(child.metadata["parent_page"], parent.metadata["page"])
            self.assertEqual(child.metadata["parent_page_end"], parent.metadata["page_end"])
            self.assertLessEqual(child.metadata["parent_page"], child.metadata["page"])
            self.assertLessEqual(child.metadata["page"], child.metadata["parent_page_end"])

    def test_parent_child_invariant_still_holds(self) -> None:
        report = validate_parent_child(self.parents, self.children)
        self.assertTrue(report["is_valid"], report["errors"][:3])

    def test_empty_pages_are_skipped_without_shifting_page_numbers(self) -> None:
        pages = [
            _page(0, "alpha", 5),
            {"text": "   ", "metadata": {"page": 1}},
            _page(2, "gamma", 5),
        ]
        parents = create_parent_chunks(pages, "SBI", "gap.pdf", chunk_size=60, chunk_overlap=0)
        gamma_parents = [p for p in parents if "gamma" in p.text and "alpha" not in p.text]
        self.assertTrue(gamma_parents)
        for parent in gamma_parents:
            self.assertEqual(parent.metadata["page"], 2)

    def test_identical_pages_get_increasing_page_numbers(self) -> None:
        # Same text on every page: a naive str.find would map all chunks to page 0.
        text = " ".join(f"same{i}" for i in range(40))
        pages = [{"text": text, "metadata": {"page": n}} for n in range(3)]
        parents = create_parent_chunks(pages, "SBI", "dup.pdf", chunk_size=120, chunk_overlap=0)
        page_list = [p.metadata["page"] for p in parents]
        self.assertEqual(page_list, sorted(page_list))
        self.assertEqual(page_list[-1], 2)
        children = create_child_chunks(parents, child_chunk_size=40, child_chunk_overlap=0)
        self.assertEqual(children[-1].metadata["page"], 2)


if __name__ == "__main__":
    unittest.main()

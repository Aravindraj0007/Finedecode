"""Re-index data/raw while reusing embeddings from an existing index.

Why: embedding ~6k chunks with bge-m3 takes ~3 h on this CPU. Most child chunks
are byte-identical between pipeline versions (e.g. the page fix changes only
metadata), and the same model + same text gives the same vector. So we look up
each chunk's vector by its exact text in a previous index and only embed misses.

This is an evaluation/developer shortcut, not part of the serving path.

Usage:
  QDRANT_PATH=.eval/qdrant_phase2 python eval/ingest_reusing_vectors.py --source .eval/qdrant_baseline
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

import numpy as np
from qdrant_client import QdrantClient

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from backend.ingestion import embedder, ingest_pipeline  # noqa: E402
from config import settings  # noqa: E402


def load_vectors(source_path: str, collection: str) -> dict[str, np.ndarray]:
    client = QdrantClient(path=source_path)
    cache: dict[str, np.ndarray] = {}
    offset = None
    while True:
        points, offset = client.scroll(collection, limit=500, offset=offset, with_payload=["child_text"], with_vectors=True)
        for point in points:
            cache[point.payload["child_text"]] = np.asarray(point.vector, dtype=np.float32)
        if offset is None:
            break
    client.close()
    return cache


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--source", required=True, help="Qdrant path of the index to reuse vectors from")
    args = parser.parse_args()
    if Path(args.source).resolve() == Path(settings.QDRANT_PATH).resolve():
        raise SystemExit("--source must differ from QDRANT_PATH")

    cache = load_vectors(args.source, settings.QDRANT_BANK_COLLECTION)
    stats = {"hits": 0, "misses": 0}
    real_embed = embedder.embed_texts

    def cached_embed(texts: list[str], *args, **kwargs) -> np.ndarray:
        missing = [t for t in texts if t not in cache]
        if missing:
            for text, vector in zip(missing, real_embed(missing, *args, **kwargs)):
                cache[text] = vector
        stats["hits"] += len(texts) - len(missing)
        stats["misses"] += len(missing)
        return np.stack([cache[t] for t in texts])

    ingest_pipeline.embed_texts = cached_embed  # the pipeline imported the name directly
    ingest_pipeline.get_vector_dimension = lambda: 1024 if not cache else len(next(iter(cache.values())))

    from scripts.ingest_all import main as ingest_all

    code = ingest_all([])
    print(f"vector reuse: {stats['hits']} hits, {stats['misses']} embedded")
    return code


if __name__ == "__main__":
    sys.exit(main())

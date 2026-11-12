"""Model singletons load once even when first requested from many threads."""

import threading
import time
import unittest
from concurrent.futures import ThreadPoolExecutor
from unittest.mock import patch

import numpy as np

from backend.ingestion import embedder
from backend.retrieval import reranker


class _SlowModel:
    created = 0
    lock = threading.Lock()

    def __init__(self, *args, **kwargs):
        time.sleep(0.1)  # widen the window in which a race would happen
        with _SlowModel.lock:
            _SlowModel.created += 1

    def encode(self, texts, **kwargs):
        return np.zeros((len(texts), 4))


def _call_concurrently(function, threads: int = 6) -> list:
    with ThreadPoolExecutor(threads) as pool:
        return list(pool.map(lambda _: function(), range(threads)))


class SingletonTests(unittest.TestCase):
    def setUp(self):
        _SlowModel.created = 0

    def test_embedding_model_is_loaded_once(self):
        with patch.object(embedder, "_model", None), patch.object(embedder, "_vector_dimension", None), \
                patch.object(embedder, "SentenceTransformer", _SlowModel):
            models = _call_concurrently(embedder.get_embedding_model)
            self.assertEqual(embedder.get_vector_dimension(), 4)
        self.assertEqual(_SlowModel.created, 1)
        self.assertTrue(all(model is models[0] for model in models))

    def test_reranker_is_loaded_once(self):
        with patch.object(reranker, "_model", None), patch.object(reranker, "_load_failed", False), \
                patch.object(reranker, "CrossEncoder", _SlowModel):
            models = _call_concurrently(reranker.get_reranker_model)
        self.assertEqual(_SlowModel.created, 1)
        self.assertTrue(all(model is models[0] for model in models))


if __name__ == "__main__":
    unittest.main()

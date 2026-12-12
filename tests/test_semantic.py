import unittest
from unittest.mock import patch
from tempfile import TemporaryDirectory
import tests
import numpy as np
from rag import semantic, QdrantMathStore, retrieve_multi_query_knowledge
from agents.tester.retrieval import summary


class Encoder:
    def __init__(self):
        self.batches = 0

    def embed(self, texts, **kwargs):
        self.batches += len(texts) > 1
        for text in texts:
            yield np.array([1., 0.] if "уникальность" in text else [0., 1.])


class TestSemantic(unittest.TestCase):
    def test_persistent_index_and_refresh(self):
        model = Encoder()
        with TemporaryDirectory() as folder, patch("rag.semantic.encoder", return_value=model):
            for i in range(2):
                db = QdrantMathStore(folder)
                try:
                    semantic.search(db, "тест", 1, "e5")
                    self.assertEqual(model.batches, 1)
                    if i:
                        self.assertTrue(db.add_theorem(dict(id="new", theorem="уникальность", content="test")))
                        self.assertEqual(semantic.search(db, "уникальность", 1, "e5")[0]["id"], "new")
                        self.assertEqual(model.batches, 2)
                finally:
                    db.close()

    def test_failure_is_visible_and_benchmark_never_substitutes(self):
        with patch("rag.semantic.search", side_effect=RuntimeError):
            _, chunks = retrieve_multi_query_knowledge(["Ролля"], mode="fusion")
            self.assertIn("резервный", chunks[0]["origin"])
            with self.assertRaises(RuntimeError):
                retrieve_multi_query_knowledge(["Ролля"], mode="fusion", strict=True)

    def test_fusion_unique(self):
        with patch("rag.semantic.encoder", return_value=Encoder()):
            with patch("rag.retriever.qdrant_store", QdrantMathStore(":memory:")) as db:
                try:
                    _, chunks = retrieve_multi_query_knowledge(["Ролля", "Ферма"], 3, "fusion", strict=True)
                    self.assertEqual(len({c["id"] for c in chunks}), 3)
                finally:
                    db.close()

    def test_metrics(self):
        self.assertEqual(summary([dict(rank=i, ms=i) for i in (0, 1, 2, 3)]), (4, 1, 3, .458, 1.5, 3))

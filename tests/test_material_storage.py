import os
import unittest
from unittest.mock import patch
from uuid import uuid4

import tests
from backend.storage import Store
from rag.qdrant_store import QdrantMathStore


class PersistentMaterials(unittest.TestCase):
    def setUp(self):
        self.item = dict(id=str(uuid4()), theorem="Делимость", content="Тестовый материал", category="Тест")
        self.index = QdrantMathStore(":memory:")
        self.addCleanup(self.index.close)

    def test_restore_and_rollback(self):
        store = Store(":memory:")
        self.addCleanup(store.close)
        count = self.index.count()
        with self.index.use_repository(store):
            with patch.object(store, "add_materials", side_effect=RuntimeError):
                with self.assertRaises(RuntimeError):
                    self.index.add_many([self.item])
            self.assertEqual(self.index.count(), count)
            self.assertEqual(self.index.add_many([self.item, self.item]), 1)
        self.assertEqual(self.index.count(), count)
        with self.index.use_repository(store):
            self.assertEqual(self.index.count(), count + 1)
            self.assertEqual(self.index.get_theorem_by_id(self.item["id"])["content"], self.item["content"])
            self.assertEqual(self.index.add_many([self.item]), 0)

    @unittest.skipUnless(os.getenv("AT_TEST_POSTGRES"), "Нужна отдельная тестовая база")
    def test_pg_restart(self):
        db = Store(os.environ["AT_TEST_POSTGRES"])
        try:
            with self.index.use_repository(db):
                self.assertEqual(self.index.add_many([self.item]), 1)
        finally:
            db.close()
        db = Store(os.environ["AT_TEST_POSTGRES"])
        try:
            db.db.close()
            with self.index.use_repository(db):
                self.assertIsNotNone(self.index.get_theorem_by_id(self.item["id"]))
        finally:
            with db.transaction() as sql:
                sql("DELETE FROM at_materials WHERE id=?", (self.item["id"],))
            db.close()

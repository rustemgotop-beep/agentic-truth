import re
import json
import os
from pathlib import Path
from threading import RLock
from uuid import uuid4
import atexit
from contextlib import contextmanager
from typing import List, Dict, Any, Optional
from sklearn.feature_extraction.text import TfidfVectorizer
from qdrant_client import QdrantClient
from qdrant_client.models import VectorParams, Distance, PointStruct
from rag.corpus import MATH_SEED_CORPUS

COLLECTION_NAME = "math_theorems"
DEFAULT_DB_PATH = os.getenv("QDRANT_PATH") or str(Path(__file__).resolve().parents[1] / "qdrant_db")


class QdrantMathStore:
    """Корпус и пользовательский JSON служат источниками для локального индекса."""

    def __init__(self, persistent_path: str = DEFAULT_DB_PATH):
        self.persistent_path = str(persistent_path)
        self.collection_name = COLLECTION_NAME
        self._lock = RLock()
        self.read_only = False
        self._repository = None
        self.custom_path = (None if self.persistent_path == ":memory:" else
                            Path(persistent_path) / "user_theorems.json")
        self.client = self._init_client()
        self.vectorizer = TfidfVectorizer(analyzer="char_wb", ngram_range=(3, 5), sublinear_tf=True)
        try:
            previous = self._payloads()
            seed_ids = {item["id"] for item in MATH_SEED_CORPUS}
            if self.custom_path and self.custom_path.exists():
                self.custom = json.loads(self.custom_path.read_text(encoding="utf-8"))
            else:
                # Сохраняем добавления старой версии до первой перестройки индекса.
                self.custom = [item for item in previous if item.get("id") not in seed_ids]
                if not self.read_only:
                    self._save(self.custom)
            self._index(previous)
        except Exception:
            self.client.close()
            raise
        atexit.register(self.close)

    def _payloads(self):
        if self.collection_name not in {c.name for c in self.client.get_collections().collections}:
            return []
        records, offset = [], None
        while True:
            points, offset = self.client.scroll(self.collection_name, limit=100, offset=offset,
                                                with_payload=True, with_vectors=False)
            records.extend(dict(p.payload) for p in points)
            if offset is None:
                return records

    @contextmanager
    def use_repository(self, repository):
        """Postgres owns imported documents. Never copy a local workspace into it."""
        with self._lock:
            if self._repository is not None or self.read_only:
                raise RuntimeError("Индекс материалов уже занят")
            local = self.custom
            self.custom = repository.materials()
            self._repository = repository
        try:
            with self._lock:
                if local != self.custom:
                    self._index()
            yield
        finally:
            with self._lock:
                self._repository = None
                if local != self.custom:
                    self.custom = local
                    self._index()

    def _save(self, items):
        if self.custom_path:
            tmp = self.custom_path.with_suffix(".tmp")
            tmp.write_text(json.dumps(items, ensure_ascii=False, indent=2), encoding="utf-8")
            tmp.replace(self.custom_path)

    def _index(self, previous=None):
        self.theorems_registry = [dict(t) for t in MATH_SEED_CORPUS] + self.custom
        self.semantic_ready = set()
        self._fit_vectorizer()
        if previous == [dict(t, _index_version=2) for t in self.theorems_registry]:
            return
        if self.collection_name in {c.name for c in self.client.get_collections().collections}:
            self.client.delete_collection(collection_name=self.collection_name)
        self.client.create_collection(collection_name=self.collection_name,
            vectors_config=VectorParams(size=self.vector_dim, distance=Distance.COSINE))
        self._upsert_corpus()

    def _format_text_for_embedding(self, item: Dict[str, Any]) -> str:
        """Объединяет заголовок, категорию, теги, формулы, контент и цитату для максимальной релевантности поиска."""
        category = item.get("category", "")
        tags = " ".join(item.get("tags", []))
        formula = item.get("latex_formula", "")
        return f"{item.get('theorem', '')} {category} {tags} {formula} {item.get('content', '')} {item.get('citation', '')}"

    def _fit_vectorizer(self):
        """Обучает векторизатор на всех зарегистрированных теоремах."""
        texts = [self._format_text_for_embedding(t) for t in self.theorems_registry]
        self.vectors = self.vectorizer.fit_transform(texts).toarray()
        self.vector_dim = self.vectors.shape[1]

    def _init_client(self) -> QdrantClient:
        """Безопасная инициализация клиента с защитой от блокировки файлов."""
        if self.persistent_path == ":memory:":
            return QdrantClient(location=":memory:")
        try:
            os.makedirs(self.persistent_path, exist_ok=True)
            return QdrantClient(path=self.persistent_path)
        except RuntimeError as error:
            if "already accessed" not in str(error):
                raise
            self.read_only = True
            print("База занята. Открыта локальная копия только для чтения.")
            return QdrantClient(location=":memory:")

    def _upsert_corpus(self):
        """Пакетная вставка всех теорем корпуса в Qdrant."""
        points = []
        for i, (item, vec) in enumerate(zip(self.theorems_registry, self.vectors)):
            points.append(
                PointStruct(
                    id=i + 1,
                    vector=vec.tolist(),
                    payload=dict(item, _index_version=2)
                )
            )
        self.client.upsert(collection_name=self.collection_name, points=points)
        print(f"[Qdrant] Синхронизировано {len(points)} теорем (размерность векторов: {self.vector_dim})")

    def search(self, query: str, top_k: int = 3, min_score: float = 0.02) -> List[Dict[str, Any]]:
        """
        Поиск по символьным TF-IDF-векторам по коллекции теорем Qdrant.
        """
        if not query or not query.strip():
            return []

        with self._lock:
            topic = re.sub(r"^(?:докажи(?:те)?|верно ли)[,:]?\s+(?:что\s+)?", "", query.strip(), flags=re.I)
            query_vec = self.vectorizer.transform([topic]).toarray()[0].tolist()
            response = self.client.query_points(
                collection_name=self.collection_name,
                query=query_vec,
                limit=top_k
            )

            results: List[Dict[str, Any]] = []
            for pt in response.points:
                score = float(pt.score)
                if score >= min_score:
                    results.append({
                        "id": pt.payload.get("id", str(pt.id)),
                        "score": round(score, 4),
                        "category": pt.payload.get("category", "Математический анализ"),
                        "theorem": pt.payload.get("theorem", ""),
                        "source": pt.payload.get("source", ""),
                        "content": pt.payload.get("content", ""),
                        "citation": pt.payload.get("citation", ""),
                        "latex_formula": pt.payload.get("latex_formula", ""),
                        "tags": pt.payload.get("tags", [])
                    })
            return results

    def get_categories(self) -> List[str]:
        """Возвращает уникальные разделы математического анализа из базы."""
        cats = []
        for t in self.theorems_registry:
            cat = t.get("category", "Математический анализ")
            if cat not in cats:
                cats.append(cat)
        return cats

    def get_theorem_by_id(self, theorem_id: str) -> Optional[Dict[str, Any]]:
        """Поиск теоремы по её уникальному идентификатору."""
        for t in self.theorems_registry:
            if t.get("id") == theorem_id:
                return dict(t)
        return None

    def list_theorems(self) -> List[Dict[str, Any]]:
        """Возвращает список всех теорем в базе данных."""
        return [dict(t) for t in self.theorems_registry]

    def count(self) -> int:
        """Возвращает число записей в векторной базе."""
        try:
            return self.client.count(collection_name=self.collection_name).count
        except Exception:
            return len(self.theorems_registry)

    def stats(self) -> Dict[str, Any]:
        """Возвращает сводные метрики и состояние векторной БД."""
        return {
            "collection_name": self.collection_name,
            "persistent_path": self.persistent_path,
            "points_count": self.count(),
            "vector_dimension": self.vector_dim,
            "distance_metric": "COSINE",
            "vectorizer": "TF-IDF (char_wb n-grams 3-5)",
            "status": "ready", "read_only": self.read_only
        }

    def add_theorem(self, theorem: Dict[str, Any]) -> bool:
        return bool(self.add_many([theorem]))

    def add_many(self, theorems):
        """Сохраняет новые материалы и обновляет индекс один раз на всю пачку."""
        if self.read_only:
            return 0
        with self._lock:
            ids = {item["id"] for item in self.theorems_registry}
            fresh = []
            for theorem in theorems:
                if not theorem.get("theorem", "").strip() or not theorem.get("content", "").strip():
                    continue
                item = dict(theorem)
                item["id"] = item.get("id") or f"custom_{uuid4().hex}"
                if item["id"] not in ids:
                    fresh.append(item)
                    ids.add(item["id"])
            if not fresh:
                return 0
            old = self.custom
            updated = old + fresh
            self.custom = updated
            try:
                self._index()
                if self._repository is not None:
                    self._repository.add_materials(fresh)
                else:
                    self._save(updated)
            except Exception:
                self.custom = old
                self._index()
                raise
            return len(fresh)

    def close(self):
        """Корректное закрытие клиента Qdrant при завершении программы."""
        atexit.unregister(self.close)
        try:
            if hasattr(self, "client") and self.client is not None:
                self.client.close()
        except Exception:
            pass


# Глобальный синглтон векторного хранилища
qdrant_store = QdrantMathStore()

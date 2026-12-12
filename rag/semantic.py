"""Локальные эмбеддинги. Сеть используется только при явной подготовке модели."""
import hashlib
import json
import os
from functools import lru_cache
from pathlib import Path
from threading import RLock

from qdrant_client.models import Distance, PointStruct, VectorParams

MODELS = {"minilm": "sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2",
          "e5": "intfloat/multilingual-e5-small"}
CACHE = Path(os.getenv("EMBEDDING_CACHE") or Path(__file__).resolve().parents[1] / ".venv/embeddings")
_model_lock = RLock()


def available(name):
    filename = "onnx/model_quantized.onnx" if name == "e5" else "model_optimized.onnx"
    repo = "Xenova--multilingual-e5-small" if name == "e5" else "Qdrant--paraphrase-multilingual-MiniLM-L12-v2-onnx-Q"
    return any(p.is_file() for p in CACHE.glob(f"models--{repo}/snapshots/*/{filename}"))


def load_model(name, download=False):
    from fastembed import TextEmbedding
    if name == "e5" and not any(m["model"] == MODELS[name] for m in TextEmbedding.list_supported_models()):
        from fastembed.common.model_description import PoolingType, ModelSource
        TextEmbedding.add_custom_model(
            model=MODELS[name], pooling=PoolingType.MEAN, normalization=True, dim=384,
            sources=ModelSource(hf="Xenova/multilingual-e5-small"), model_file="onnx/model_quantized.onnx",
        )
    return TextEmbedding(MODELS[name], cache_dir=str(CACHE), threads=3, local_files_only=not download)


@lru_cache(maxsize=2)
def encoder(name):
    return load_model(name)


def document(item):
    return " ".join([item["theorem"], " ".join(item.get("tags", [])), item["content"]])


def index(client, items, name, collection):
    texts = [("passage: " if name == "e5" else "") + document(item) for item in items]
    data = [(item["id"], text) for item, text in zip(items, texts)]
    signature = hashlib.sha256(json.dumps([MODELS[name], data], ensure_ascii=False).encode()).hexdigest()
    if client.collection_exists(collection):
        first = client.retrieve(collection, ids=[1], with_payload=True)
        if (first and first[0].payload.get("signature") == signature
                and client.count(collection).count == len(items)):
            return
    vectors = list(encoder(name).embed(texts, batch_size=16))
    points = [PointStruct(id=i, vector=v.tolist(), payload={"signature": signature, "id": item["id"]})
              for i, (item, v) in enumerate(zip(items, vectors, strict=True), 1)]
    if client.collection_exists(collection):
        client.delete_collection(collection)
    client.create_collection(collection, vectors_config=VectorParams(size=len(vectors[0]), distance=Distance.COSINE))
    client.upsert(collection, points=points, wait=True)


def search(store, query, limit, name):
    collection = f"math_{name}_v1"
    if name == "e5":
        query = "query: " + query
    with _model_lock:
        model = encoder(name)
    vector = next(model.embed([query])).tolist()
    with store._lock:
        if name not in store.semantic_ready:
            index(store.client, store.theorems_registry, name, collection)
            store.semantic_ready.add(name)
        hits = store.client.query_points(collection, query=vector, limit=limit).points
        return [dict(store.get_theorem_by_id(hit.payload["id"]), score=float(hit.score)) for hit in hits]


if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser()
    parser.add_argument("models", nargs="+", choices=list(MODELS))
    for model in parser.parse_args().models:
        print(model, len(next(load_model(model, download=True).embed(["проверка"]))), CACHE)

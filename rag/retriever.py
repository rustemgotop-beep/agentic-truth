import re
from rag import semantic
from typing import List, Tuple
from core.state import SourceChunk
from core.config import config
from rag.qdrant_store import qdrant_store


def retrieve_math_knowledge(query: str, top_k: int = 3) -> Tuple[str, List[SourceChunk]]:
    """
    Гибридный RAG-ретривер:
    1. Выполняет семантический векторный поиск по локальной базе данных Qdrant.
    2. При наличии ключа TAVILY_API_KEY дополняет контекст внешним веб-поиском.
    3. Формирует строгий математический контекст с формулами и первоисточниками (Зорич, Фихтенгольц, Кудрявцев).
    """
    chunks: List[SourceChunk] = []

    # 1. Векторный поиск через Qdrant
    qdrant_results = qdrant_store.search(query, top_k=top_k)
    chunks.extend(_chunk(res) for res in qdrant_results)

    # 2. Поиск через Tavily (если сконфигурирован в .env)
    if config.tavily_api_key:
        try:
            from langchain_tavily import TavilySearch
            search_tool = TavilySearch(max_results=2, tavily_api_key=config.tavily_api_key)
            raw = search_tool.invoke(f"{query} математический анализ формулировка теорема доказательство")
            items = raw.get("results", []) if isinstance(raw, dict) else (raw if isinstance(raw, list) else [])

            for res in items:
                if isinstance(res, dict) and res.get("content"):
                    chunks.append({
                        "id": res.get("url", ""),
                        "source": res.get("url", "Веб-источник"),
                        "content": res.get("content", "").strip(),
                        "origin": "Tavily Web Search"
                    })
        except Exception as e:
            print(f"Ошибка внешнего Tavily RAG: {e}. Используется база Qdrant.")

    return _context(chunks), chunks


def _chunk(item):
    content = "\n".join(filter(None, (item["theorem"], item.get("latex_formula"),
                                       item.get("citation"), item["content"])))
    return {"id": item["id"], "source": item["source"], "content": content,
            "origin": f"Векторная БД Qdrant (score={item['score']:.2f})"}


def _context(chunks):
    return "\n\n".join(f"[{i}] {c['source']}\n{c['content']}" for i, c in enumerate(chunks, 1))


MODES = ("tfidf", "hybrid", "minilm", "minilm_rrf", "semantic", "fusion")


def _rank(query, mode):
    name = "minilm" if mode.startswith("minilm") else "e5"
    if mode in ("semantic", "minilm"):
        return semantic.search(qdrant_store, query, 8, name)
    hits = qdrant_store.search(query, top_k=4 if mode == "tfidf" else 8)
    if mode == "tfidf":
        return hits
    terms = set(re.findall(r"\w{4,}", query.lower()))
    for rank, hit in enumerate(hits, 1):
        title = set(re.findall(r"\w{4,}", hit["theorem"].lower()))
        hit["weight"] = hit["score"] / rank + 0.3 * len(terms & title) / max(len(terms), 1)
    hits.sort(key=lambda hit: hit["weight"], reverse=True)
    if mode == "hybrid":
        return hits
    # Reciprocal Rank Fusion. Ранги сопоставимы даже при разных шкалах косинусных оценок.
    combined = {}
    for ranking in (hits, semantic.search(qdrant_store, query, 8, name)):
        for rank, item in enumerate(ranking, 1):
            record = combined.setdefault(item["id"], dict(item, weight=0.0))
            record["weight"] += 1 / (2 + rank)
    return sorted(combined.values(), key=lambda hit: hit["weight"], reverse=True)


def retrieve_multi_query_knowledge(queries: List[str], max_total_chunks: int = 4, mode: str = "hybrid",
                                   *, strict=False, local_only=False) -> Tuple[str, List[SourceChunk]]:
    """Учитываем все подзапросы и отдаём приоритет исходной формулировке."""
    if mode not in MODES:
        raise ValueError(f"Неизвестный режим поиска {mode}")
    scores, records = {}, {}
    queries = list(dict.fromkeys(q.strip() for q in queries if q.strip()))[:6]
    for index, query in enumerate(queries):
        try:
            ranked = _rank(query, mode)
        except Exception as exc:
            if strict or mode in ("tfidf", "hybrid"):
                raise
            _, chunks = retrieve_multi_query_knowledge(queries, max_total_chunks, "hybrid", strict=True)
            for chunk in chunks:
                chunk["origin"] += f" · резервный TF-IDF ({type(exc).__name__})"
            return _context(chunks), chunks
        for rank, item in enumerate(ranked, 1):
            key = item["id"]
            weight = 2 if index == 0 else 1
            scores[key] = scores.get(key, 0) + weight * item.get("weight", item["score"] / rank)
            records.setdefault(key, item)
    if not records and queries and not strict and not local_only:
        return retrieve_math_knowledge(queries[0], top_k=max_total_chunks)
    keys = sorted(scores, key=scores.get, reverse=True)[:max_total_chunks]
    chunks = [_chunk(records[key]) for key in keys]
    for key, chunk in zip(keys, chunks):
        label = "MiniLM" if mode.startswith("minilm") else "E5"
        if mode in ("fusion", "minilm_rrf"):
            chunk["origin"] = f"Qdrant · TF-IDF + {label} · RRF {scores[key]:.3f}"
        elif mode in ("semantic", "minilm"):
            chunk["origin"] += f" · {label}"
    return _context(chunks), chunks

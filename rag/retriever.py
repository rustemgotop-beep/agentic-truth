import re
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


def retrieve_multi_query_knowledge(queries: List[str], max_total_chunks: int = 4, mode: str = "hybrid") -> Tuple[str, List[SourceChunk]]:
    """Учитываем все подзапросы и отдаём приоритет исходной формулировке."""
    scores, records = {}, {}
    queries = list(dict.fromkeys(q.strip() for q in queries if q.strip()))[:6]
    for index, query in enumerate(queries):
        for rank, item in enumerate(qdrant_store.search(query, top_k=8 if mode == "hybrid" else 4), 1):
            key = item["id"]
            weight = 2 if index == 0 else 1
            terms = set(re.findall(r"\w{4,}", query.lower()))
            title = set(re.findall(r"\w{4,}", item["theorem"].lower()))
            bonus = 0.3 * len(terms & title) / max(len(terms), 1) if mode == "hybrid" else 0
            scores[key] = scores.get(key, 0) + weight * (item["score"] / rank + bonus)
            if key not in records or records[key]["score"] < item["score"]:
                records[key] = item
    if not records and queries:
        return retrieve_math_knowledge(queries[0], top_k=max_total_chunks)
    keys = sorted(scores, key=scores.get, reverse=True)[:max_total_chunks]
    chunks = [_chunk(records[key]) for key in keys]
    return _context(chunks), chunks

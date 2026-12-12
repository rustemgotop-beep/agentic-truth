"""Изолированное сравнение поисковых алгоритмов без LLM, Tavily и подзапросов."""
from math import ceil
from statistics import median
from time import perf_counter

from agents.tester.suite import FULL_CASES
from rag.retriever import MODES, retrieve_multi_query_knowledge


def measure(cases, mode):
    retrieve_multi_query_knowledge(["разогрев индекса"], 3, mode, strict=True)
    rows = []
    for case in cases:
        start = perf_counter()
        _, chunks = retrieve_multi_query_knowledge([case["query"]], 3, mode, strict=True)
        latency = (perf_counter() - start) * 1000
        ids = [chunk["id"] for chunk in chunks]
        target = case["expected_source"]
        rank = ids.index(target) + 1 if target in ids else 0
        rows.append(dict(case, rank=rank, ms=latency, ids=ids))
    return rows


def summary(rows):
    times = sorted(row["ms"] for row in rows)
    ranks = [row["rank"] for row in rows]
    return (len(rows), ranks.count(1), sum(bool(r) for r in ranks),
            round(sum(1/r for r in ranks if r) / len(rows), 3),
            round(median(times), 2), round(times[ceil(.95 * len(times))-1], 2))


def main():
    from rag import qdrant_store, MATH_SEED_CORPUS
    if qdrant_store.persistent_path != ":memory:" or qdrant_store.count() != len(MATH_SEED_CORPUS):
        raise SystemExit("Для воспроизводимости запустите с QDRANT_PATH=:memory:")
    cases = [c for c in FULL_CASES if c.get("expected_source")]
    results = {mode: measure(cases, mode) for mode in MODES}
    print("# Поиск на размеченных запросах\n")
    print(f"Корпус из {len(MATH_SEED_CORPUS)} карточек. На каждый запрос задан один целевой ID. "
          "Измеряется поиск по исходному тексту без GigaChat, подзапросов и дополнительных лемм. "
          "Время указано для прогретого индекса. MRR@3 даёт 1, ½ или ⅓ по позиции цели и 0 за промах.\n")
    print("| Срез | Метод | N | Hit@1 | Hit@3 | MRR@3 | p50, мс | p95, мс |\n|---|---|---:|---:|---:|---:|---:|---:|")
    for group in ("all", "true", "paraphrase", "holdout"):
        for mode, rows in results.items():
            subset = [r for r in rows if group in ("all", r["category"], r["split"])]
            print("|", group, "|", mode, "|", " | ".join(map(str, summary(subset))), "|")
    print("\nКонтрольный срез holdout пересекается с двумя тематическими группами.\n")
    print("## Место целевой карточки в тройке\n")
    print("| Карточка | " + " | ".join(MODES) + " | Запрос |\n|---|" + "---:|" * len(MODES) + "---|")
    for rows in zip(*results.values(), strict=True):
        print("|", rows[0]["expected_source"], "|", " | ".join(str(r["rank"] or "—") for r in rows),
              "|", rows[0]["query"].replace("|", "&#124;"), "|")


if __name__ == "__main__":
    main()

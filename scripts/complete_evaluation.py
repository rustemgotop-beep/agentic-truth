"""Дозамер оставшихся категорий на той же версии модели и графа."""
import json
import logging
import os
import time
from pathlib import Path


def select_remaining(suite, measured):
    matched = {r["id"]: r for r in measured if r["split"] != "control"}
    required = {r["id"] for r in suite if r["category"] in ("false", "invalid")}
    if set(matched) != required or len(matched) != len([r for r in measured if r["split"] != "control"]):
        raise ValueError("Нужен завершённый замер обеих категорий")
    rows = []
    remaining = []
    for case in suite:
        if case["id"] in matched:
            row = matched[case["id"]]
            if any(row[k] != case[k] for k in ("category", "query", "expected_verdict", "split")):
                raise ValueError("Изменилась разметка")
            rows.append(row)
        else:
            remaining.append(case)
    return rows, remaining


def main():
    if any(os.getenv(k) != v for k,v in {"QDRANT_PATH": ":memory:", "LANGSMITH_TRACING": "false",
                                         "LANGCHAIN_TRACING_V2": "false", "TAVILY_API_KEY": ""}.items()):
        raise SystemExit("Используй изолированное окружение бенчмарка")
    logging.disable(logging.WARNING)
    from agents.tester.agent import TesterAgent
    from agents.tester.suite import FULL_CASES
    from core.config import config
    contrast = json.loads(Path("reports/review-final.json").read_text())
    if not config.gigachat_credentials or contrast["model"] != config.gigachat_model:
        raise SystemExit("Проверь настройки модели")
    rows, rest = select_remaining(FULL_CASES, contrast["results"])
    path = Path("reports/full-final.json")
    tester = TesterAgent()
    attempts = []
    if path.exists():
        saved = json.loads(path.read_text())
        extra = saved["results"][len(rows):]
        if (saved["results"][:len(rows)] != rows or saved["model"] != config.gigachat_model or
                [r["query"] for r in extra] != [r["query"] for r in rest[:len(extra)]]):
            raise SystemExit("Изменились условия замера")
        rows.extend(extra)
        rest = rest[len(extra):]
        attempts = saved["rate_limited"]

    def save():
        tmp = path.with_suffix(".tmp")
        tmp.write_text(json.dumps(dict(model=config.gigachat_model, revision="5c0796c",
                       retrieval="hybrid", results=rows, rate_limited=attempts,
                       metrics=tester.evaluate_metrics(rows)), ensure_ascii=False, indent=2))
        tmp.replace(path)

    for case in rest:
        time.sleep(2)
        while True:
            row = tester.run_benchmark(cases=[case])["results"][0]
            if "RateLimitError" not in (row["model_error"], row["review_error"]):
                break
            attempts.append(row)
            save()
            if len(attempts) >= 2:
                raise SystemExit("Повторное ограничение провайдера")
            time.sleep(65)
        rows.append(row)
        save()
        print(len(rows), row["id"], row["verdict"], row["decision_code"], row["tokens"], flush=True)
        if all(r["model_error"] and not r["tokens"] for r in rows[-3:]):
            raise SystemExit("Три запуска без измеренного ответа")


if __name__ == "__main__":
    main()

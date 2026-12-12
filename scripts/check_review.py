"""Повторная проверка разбора решений на контрастных примерах."""
import json
import logging
import os
from pathlib import Path

# В исходной категории invalid все ответы отрицательны. Добавим правильные решения.
VALID = [
    "Если a=b, то a²=ab, поскольку обе части равенства умножены на a.",
    "У |x| справа в нуле производная 1, слева −1, поэтому производной в нуле нет.",
    "Функция x на [0,1] достигает максимума 1 в правом конце, так как x≤1 и 1 входит в отрезок.",
    "Функция x³ не имеет экстремума в 0, так как принимает разные знаки в любой окрестности 0.",
    "Ряд с членами n/(n+1) расходится, так как его член стремится к 1, а не к нулю.",
    "Уравнение x²=4 равносильно (x−2)(x+2)=0, поэтому корни 2 и −2.",
]


def cases(suite):
    rows = [r for r in suite if r["category"] == "invalid"]
    for i, text in enumerate(VALID, 1):
        rows.insert(2*i-1, dict(id=f"valid-{i:02}", category="valid", expected_verdict="ACCEPT",
                               split="control", query="Проверь доказательство. " + text))
    return rows


def main():
    if any(os.getenv(k) != v for k,v in {"QDRANT_PATH": ":memory:", "LANGSMITH_TRACING": "false",
                                         "LANGCHAIN_TRACING_V2": "false", "TAVILY_API_KEY": ""}.items()):
        raise SystemExit("Используй изолированное окружение бенчмарка")
    logging.disable(logging.WARNING)
    from agents.tester.agent import TesterAgent
    from agents.tester.suite import FULL_CASES
    from core.config import config
    if not config.gigachat_credentials:
        raise SystemExit("Отсутствует доступ к модели")
    path = Path("reports/review-contrast.json")
    if path.exists():
        raise SystemExit("Результаты уже есть")
    tester = TesterAgent()
    rows = []
    for case in cases(FULL_CASES):
        row = tester.run_benchmark(cases=[case])["results"][0]
        rows.append(row)
        print(row["id"], row["verdict"], row["decision_code"], row["tokens"], flush=True)
        path.write_text(json.dumps(dict(model=config.gigachat_model, results=rows,
                                        metrics=tester.evaluate_metrics(rows)), ensure_ascii=False, indent=2))
        if not row["tokens"] and row["model_error"]:
            break


if __name__ == "__main__":
    main()

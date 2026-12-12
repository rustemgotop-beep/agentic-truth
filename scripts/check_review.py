"""Повторная проверка разбора решений на контрастных примерах."""
import json
import logging
import os
import time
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
    claims = [r for r in suite if r["category"] == "false"]
    controls = [dict(id=f"claim-{i:02}", category="valid_claim", expected_verdict="ACCEPT",
                     split="control", query="Проверь утверждение. " + text)
                for i,text in enumerate([
                    "У гладкой биекции R на R с всюду положительной производной обратная функция дифференцируема.",
                    "Любая дифференцируемая на R функция непрерывна на R.",
                    "Всякая ограниченная монотонная вещественная последовательность сходится.",
                ], 1)]
    # Сначала контроль ложного принятия, затем чередуем две ветви.
    order = [claims.pop(), controls[0], rows.pop(0), rows.pop(0), *controls[1:]]
    while rows or claims:
        if rows:
            order.append(rows.pop(0))
        if claims:
            order.append(claims.pop(0))
    return order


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
    path = Path("reports/review-final.json")
    tester = TesterAgent()
    saved = json.loads(path.read_text()) if path.exists() else {}
    rows = saved.get("results", [])
    attempts = saved.get("rate_limited", [])
    ordered = cases(FULL_CASES)
    if saved and (saved["model"] != config.gigachat_model or
                  [r["query"] for r in rows] != [c["query"] for c in ordered[:len(rows)]]):
        raise SystemExit("Изменились условия замера")
    for case in ordered[len(rows):]:
        time.sleep(2)
        row = tester.run_benchmark(cases=[case])["results"][0]
        if "RateLimitError" in (row["model_error"], row["review_error"]):
            attempts.append(row)
            path.write_text(json.dumps(dict(model=config.gigachat_model, results=rows,
                                            rate_limited=attempts), ensure_ascii=False, indent=2))
            if len(attempts) >= 2:
                raise SystemExit("Повторное ограничение провайдера")
            time.sleep(65)
            row = tester.run_benchmark(cases=[case])["results"][0]
            if "RateLimitError" in (row["model_error"], row["review_error"]):
                raise SystemExit("Повторное ограничение провайдера")
        rows.append(row)
        print(row["id"], row["verdict"], row["decision_code"], row["tokens"], flush=True)
        path.write_text(json.dumps(dict(model=config.gigachat_model, results=rows,
                                        rate_limited=attempts, metrics=tester.evaluate_metrics(rows)), ensure_ascii=False, indent=2))
        if len(rows) >= 3 and all(not r["tokens"] and r["model_error"] for r in rows[-3:]):
            break


if __name__ == "__main__":
    main()

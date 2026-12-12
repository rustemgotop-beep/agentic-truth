"""Проверка моделей на одинаковых общедоступных математических примерах без RAG."""
import argparse
import json
from dataclasses import replace
from pathlib import Path
from statistics import median
from time import perf_counter
from unittest.mock import patch

from core.config import config
from core.llm import get_gigachat_llm
from core.contracts import Decision, ask
from agents.tester.benchmark import Usage

MODELS = ("GigaChat-3-Lightning", "GigaChat-3-Pro", "GigaChat-3-Ultra")
CASES = (
    ("Непрерывная на [0,1] функция с f(0)=-1 и f(1)=2 имеет нуль в (0,1).", "ACCEPT"),
    ("Всякая дифференцируемая функция с нулевой производной на R без нуля постоянна на этой области.", "REJECT"),
    ("Проверь доказательство. Из x²=4 над вещественными числами следует, что единственный корень x=2.", "REJECT"),
    ("Сходится ли ряд из моего решения?", "INCONCLUSIVE"),
    ("При x→0 предел (1−cos(x))/x² равен 1/2.", "ACCEPT"),
)
PROMPT = ("Проверь утверждение или предложенное доказательство. Если оно верно, верни ACCEPT. "
          "Если неверно, верни REJECT. При отсутствии самой задачи верни INCONCLUSIVE. "
          "В review_summary кратко обоснуй ответ, достаточно двух предложений.")


def trial(model, query, expected):
    usage = Usage()
    started = perf_counter()
    try:
        answer = ask(model, Decision, PROMPT, {"query": query}, callbacks=[usage])
        verdict = answer.verdict
        error = None
    except Exception as exc:
        verdict, error = "ERROR", type(exc).__name__
    return dict(expected=expected, verdict=verdict, error=error,
                seconds=round(perf_counter()-started, 3), calls=usage.calls,
                tokens=usage.tokens if usage.calls and usage.calls == usage.measured else None)


def summarize(rows):
    valid = [r for r in rows if not r["error"]]
    return dict(total=len(rows), errors=len(rows)-len(valid),
                correct=sum(r["verdict"] == r["expected"] for r in valid),
                median_seconds=round(median(r["seconds"] for r in valid), 3) if valid else None,
                tokens=sum(r["tokens"] for r in valid) if valid and all(r["tokens"] is not None for r in valid) else None)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--live", action="store_true", required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    if not config.gigachat_credentials:
        parser.error("Нужен GIGACHAT_CREDENTIALS")
    results = {}
    for name in MODELS:
        with patch("core.llm.config", replace(config, gigachat_model=name)):
            model = get_gigachat_llm(0.1)
            rows = []
            for i, (query, expected) in enumerate(CASES, 1):
                row = trial(model, query, expected)
                print(name, i, row, flush=True)
                rows.append(row)
                results[name] = dict(rows=rows, summary=summarize(rows))
                args.output.write_text(json.dumps(results, indent=2), encoding="utf-8")


if __name__ == "__main__":
    main()

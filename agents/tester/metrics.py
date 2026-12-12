"""Доля совпадений с разметкой и технические показатели прогона."""


def _rate(values):
    values = list(values)
    return round(100 * sum(values) / len(values), 1) if values else None


def compute_evaluation_metrics(results):
    def checked(key):
        return _rate(r["checks"][key] for r in results if key in r.get("checks", {}))

    from math import ceil
    latency = sorted(r.get("latency_sec", 0) for r in results)
    def ratio(a, b):
        total = sum(r.get(b, 0) for r in results)
        return round(sum(r.get(a, 0) for r in results) * 100 / total, 1) if total else None
    measured = [r["tokens"] for r in results if r.get("tokens") is not None]
    return dict(
        p95_sec=latency[ceil(.95 * len(latency))-1] if latency else None,
        model_calls=sum(r.get("model_calls", 0) for r in results),
        tokens=sum(measured) if measured else None, token_rows=len(measured),
        model_error_count=sum(bool(r.get("model_error")) for r in results),
        no_progress_count=sum(r.get("decision_code") == "no_progress" for r in results),
        tool_error_count=sum(r.get("decision_code") == "tool_error" for r in results),
        revision_rate=_rate(r.get("revisions", 0)>0 for r in results),
        revision_success=_rate(r.get("success", False) for r in results if r.get("revisions")),
        coverage=_rate(r.get("verdict") in ("ACCEPT","REJECT") for r in results),
        defect_match_rate=checked("defect"), answer_accuracy=checked("answer"),
        clarification_rate=checked("clarified"),
        proof_rate=_rate(r.get("proof_available", False) for r in results if r.get("category") == "true"),
        symbolic_match_rate=ratio("symbolic_matched", "symbolic_attempts"),
        citation_validity=ratio("linked", "cited"), step_review_rate=ratio("reviewed", "steps"),
        hit_at_3=_rate(0 < (r.get("source_rank") or 0) <= 3 for r in results if r.get("expected_source")),
        demo_tool_rate=_rate(r["demo_tool"] for r in results if "demo_tool" in r),
        false_accept_rate=_rate(r.get("verdict") == "ACCEPT" for r in results if r.get("expected_verdict")=="REJECT"),

        retrieval_fallbacks=sum(bool(r.get("retrieval_fallback")) for r in results),
        formal_match_rate=checked("formal"),
        total_cases=len(results),
        avg_latency_sec=round(sum(r.get("latency_sec", 0) for r in results) / max(len(results), 1), 3),
        verdict_accuracy=checked("verdict"), source_hit_rate=checked("source"), tool_match_rate=checked("tool"),
        pass_rate=_rate(r.get("success", False) for r in results),
        inconclusive_count=sum(r.get("verdict") == "INCONCLUSIVE" for r in results),
        false_accept_count=sum(r.get("expected_verdict") == "REJECT" and r.get("verdict") == "ACCEPT"
                               for r in results),
        error_count=sum(r.get("verdict") == "ERROR" for r in results),
    )


def percent(value):
    return "—" if value is None else f"{value}%"


def format_markdown_report(metrics, results):
    lines = [
        "# Отчёт по контрольным задачам",
        f"Всего задач **{len(results)}**. Все заданные условия выполнены в **{percent(metrics['pass_rate'])}** случаев.",
        f"Без вывода **{metrics['inconclusive_count']}**. Ложных принятий **{metrics['false_accept_count']}**. "
        f"Ошибок запуска **{metrics['error_count']}**.",
        "", "Каждый показатель учитывает только задачи с соответствующей разметкой. "
        "Наличие источника в выдаче и вызов функции не гарантируют правильность доказательства.", "",
        f"Решено с вердиктом **{percent(metrics['coverage'])}**. p95 **{metrics['p95_sec']} с**. "
        f"Вызовов модели **{metrics['model_calls']}**. Токенов **{metrics['tokens'] or '—'}** "
        f"(данные по {metrics['token_rows']} задачам).",
        f"Проверено шагов **{percent(metrics['step_review_rate'])}**. "
        f"Ссылки на известные ID **{percent(metrics['citation_validity'])}**. "
        f"Повторная работа **{percent(metrics['revision_rate'])}**.", "",
        "| Проверка | Совпадения | Доля |", "|---|---:|---:|",
    ]
    for name, key in [("Вердикт", "verdict"), ("Источник в выдаче", "source"), ("Инструмент на шаге", "tool"),
                      ("Эталон вычисления", "answer"), ("Признак ошибки в разборе", "defect"),
                      ("Запрошено уточнение", "clarified")]:
        values = [r["checks"][key] for r in results if key in r.get("checks", {})]
        lines.append(f"| {name} | {sum(values)}/{len(values)} | {percent(_rate(values))} |")
    lines.extend(["", "| Задача | Ожидалось | Получено | Расхождения |", "|---|---|---|---|"])
    for row in results:
        failed = [k for k, ok in row.get("checks", {}).items() if not ok]
        reason = ", ".join(failed) or ("—" if row.get("success") else "ошибка или нет разметки")
        lines.append(f"| {row['id']} | {row.get('expected_verdict') or '—'} | {row['verdict']} | {reason} |")
    return "\n".join(lines)

"""Доля совпадений с разметкой и технические показатели прогона."""


def _rate(values):
    values = list(values)
    return round(100 * sum(values) / len(values), 1) if values else None


def compute_evaluation_metrics(results):
    def checked(key):
        return _rate(r["checks"][key] for r in results if key in r.get("checks", {}))

    return dict(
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
        "| Проверка | Совпадения | Доля |", "|---|---:|---:|",
    ]
    for name, key in [("Вердикт", "verdict"), ("Источник в выдаче", "source"), ("Вычисление нужным инструментом", "tool")]:
        values = [r["checks"][key] for r in results if key in r.get("checks", {})]
        lines.append(f"| {name} | {sum(values)}/{len(values)} | {percent(_rate(values))} |")
    lines.extend(["", "| Задача | Ожидалось | Получено | Расхождения |", "|---|---|---|---|"])
    for row in results:
        failed = [k for k, ok in row.get("checks", {}).items() if not ok]
        reason = ", ".join(failed) or ("—" if row.get("success") else "ошибка или нет разметки")
        lines.append(f"| {row['id']} | {row.get('expected_verdict') or '—'} | {row['verdict']} | {reason} |")
    return "\n".join(lines)

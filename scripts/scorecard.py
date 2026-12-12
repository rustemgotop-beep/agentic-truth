"""Rebuild the public comparison from captured per-case measurements only."""
import json
from collections import Counter
from pathlib import Path
from statistics import median

ROOT = Path(__file__).resolve().parents[1] / "reports"
LABELS = {"true": "Теоремы", "false": "Ложные тезисы", "invalid": "Ошибочные доказательства",
          "missing": "Недостаточно данных", "calc": "Вычисления", "paraphrase": "Переформулировки"}


def ratio(n, total):
    return f"{n}/{total} ({100*n/total:.1f}%)" if total else "—"


def rate(values):
    values = list(values)
    return ratio(sum(values), len(values))


def correct(rows, field="verdict"):
    return rate(r.get(field) == r["expected_verdict"] for r in rows)


def summary(report, base, original, measured):
    rows, m = report["results"], report["metrics"]
    by_id = {r["id"]: r for r in rows}
    if len(by_id) != len(rows) or m["total_cases"] != len(rows):
        raise ValueError("Повтор ID или неверный размер выборки")
    paired = [by_id[r["id"]] for r in base]
    if any((a["query"], a["expected_verdict"]) != (b["query"], b["expected_verdict"])
           for a,b in zip(base, paired)):
        raise ValueError("Разные контрольные задания")
    defined = [r for r in rows if r["verdict"] in ("ACCEPT", "REJECT")]
    negative = [r for r in rows if r["expected_verdict"] == "REJECT"]
    positive = [r for r in rows if r["expected_verdict"] == "ACCEPT"]
    substantive = [r for r in rows if r["category"] != "missing"]
    reviews = [r for r in substantive if r["review_verdict"] and r["steps"] and
               r["steps"] == r["reviewed"] and not r["review_error"]]
    drafts = [r for r in substantive if r["proof_available"]]
    revised = [r for r in rows if r["revisions"]]
    def check(key):
        return rate(r["checks"][key] for r in rows if key in r["checks"])
    def counts(group):
        return " | ".join([str(len(group)), correct(group), rate(r["success"] for r in group),
                           *[str(sum(r["verdict"] == v for r in group))
                             for v in ("ACCEPT", "REJECT", "INCONCLUSIVE", "ERROR")]])
    lines = [
        "# Сквозной бенчмарк пяти ролей",
        "",
        f"Измерено {len(rows)} из 100 задач. Модель {report['model']}, поиск {report['retrieval']}. "
        "Версия 5c0796c. Один прогон на задачу. Tester запускает граф и сравнивает его ответ с разметкой. "
        "При уточнении Координатор завершает запрос до вызова остальных ролей.",
        "",
        f"Совпадение вердиктов **{correct(rows)}**. Среди определённых ответов **{correct(defined)}**. "
        f"Доля определённых ответов на полные условия **{rate(r in defined for r in substantive)}**. "
        f"Ложные принятия на отрицательных примерах **{rate(r['verdict']=='ACCEPT' for r in negative)}**. "
        f"Ошибочные отклонения на положительных **{rate(r['verdict']=='REJECT' for r in positive)}**.",
        "",
        "## Сравнение полных прогонов", "",
        "| Показатель | 5f944d3 | 5c0796c |", "|---|---:|---:|",
        *[f"| {label} | {original['metrics'][key]} | {m[key]} |" for key,label in (
            ("verdict_accuracy", "Совпадение вердиктов, %"), ("pass_rate", "Все проверки, %"),
            ("false_accept_count", "Ложно принято из 40"), ("inconclusive_count", "Без определённого ответа из 100"),
            ("revision_rate", "Задачи с повторами, %"), ("revision_success", "Успешные среди повторов, %"),
            ("p95_sec", "p95, с"), ("model_calls", "Вызовы модели"),
            ("tokens", "Учтённые токены"), ("token_rows", "Задачи с полной статистикой токенов"))],
        "", "[Первый прогон](five-agents.json) включал два сбоя провайдера и 15 уточнений без модели. "
        "Подсчёт токенов исключает задачи с неполной статистикой. [Без модели](five-agents-offline.json) "
        "получено 100 воздержаний, из них 15 обоснованных запросов уточнения.", "",
        "## Разбиение данных итогового прогона",
        "",
        "| Группа | N | Вердикт совпал | Все проверки | Принято | Отклонено | Не определено | Сбой графа |",
        "|---|---:|---:|---:|---:|---:|---:|---:|",
        *[f"| {label} | {counts([r for r in rows if r['category']==k])} |" for k,label in LABELS.items()],
        *[f"| {key} | {counts([r for r in rows if r['split']==key])} |" for key in ("dev","holdout")],
        f"| Всего | {counts(rows)} |", "",
        "Все проверки включают дополнительные требования там, где они размечены. В частности, "
        "для заданий на поиск ошибки требуется совпадение с регулярным выражением в обосновании "
        "Скептика или Судьи. Корректная переформулировка может не совпасть с шаблоном.",
        "",
        "## Вклад ролей",
        "",
        "| Роль | Наблюдаемый показатель | Результат |", "|---|---|---:|",
        f"| Координатор | Запросил уточнение, когда оно нужно | {check('clarified')} |",
        f"| Координатор | Лишние уточнения | {rate(r['task_type']=='clarify' for r in substantive)} |",
        f"| Координатор и Доказатель | Эталон в первых трёх итоговых источниках | {rate(0 < (r['source_rank'] or 0) <= 3 for r in rows if r['expected_source'])} |",
        f"| Доказатель | Получен структурированный разбор полной задачи | {ratio(len(drafts),len(substantive))} |",
        f"| Доказатель | Совпадение собственной оценки при наличии разбора | {correct(drafts,'assessment')} |",
        f"| Доказатель | Результат SymPy совпал с эталоном | {check('answer')} |",
        f"| Скептик | Полностью проверенные разборы | {ratio(len(reviews),len(drafts))} |",
        f"| Скептик | Совпадение оценки в полных рецензиях | {correct(reviews,'review_verdict')} |",
        f"| Скептик и Судья | Распознан тип ошибки по шаблону | {check('defect')} |",
        f"| Судья | Верно отклонены отрицательные примеры | {correct(negative)} |",
        f"| Судья | Совпадение после повторного раунда | {correct(revised)} |",
        f"| Tester | Записаны результаты без сбоя графа | {rate(r['verdict']!='ERROR' for r in rows)} |",
        "",
        "Показатели ролей имеют разные знаменатели и учитывают последнее состояние графа. "
        "Совпадение вердикта не подтверждает каждый математический переход. Разметка авторская. "
        "Скептик и Судья используют одну модель, возможны общие ошибки.",
        "",
        "## Затраты и надёжность",
        "",
        f"Вызовов модели {m['model_calls']}, учтено {m['tokens']} токенов по {m['token_rows']} задачам. "
        f"Медиана {median(r['latency_sec'] for r in rows):.2f} с, p95 {m['p95_sec']} с. "
        "Время включает уточнения и ожидание модели, исключает сверку Tester с эталоном.",
        "",
        "Причины воздержания на полных задачах — " + (", ".join(
            f"{k or 'без кода'} ({v})" for k,v in Counter(r["decision_code"] for r in substantive
            if r["verdict"] == "INCONCLUSIVE").most_common()) or "нет") + ".",
        "",
        followup(original, measured),
        "## Контрольные примеры до и после",
        "",
        f"На первых примерах шести категорий dev было {correct(base)}, стало {correct(paired)}. "
        "Эти примеры использовались при разработке. Это описательное сравнение двух запусков, "
        "из него нельзя делать вывод об изменении точности на всей выборке.",
        "",
        "| ID | Эталон | ce24a5d | 5c0796c |", "|---|---|---|---|",
        *[f"| {a['id']} | {a['expected_verdict']} | {a['verdict']} | {b['verdict']} |" for a,b in zip(base,paired)],
        "",
        "## Расхождения с разметкой",
        "",
        "| ID | Ожидалось | Итог | Код | Не выполнено |", "|---|---|---|---|---|",
        *[f"| {r['id']} | {r['expected_verdict']} | {r['verdict']} | {r['decision_code'] or '—'} | "
          f"{', '.join(k for k,v in r['checks'].items() if not v) or '—'} |" for r in rows if not r["success"]],
        "", "[Итоговые измерения](full-final.json) · [Исходная версия](baseline-ce24a5d.json)", ""
    ]
    return "\n".join(lines)



def followup(original, measured):
    rows = measured["results"]
    previous = {r["id"]: r for r in original["results"]}
    if len(set(r["id"] for r in rows)) != len(rows):
        raise ValueError("Повтор измерения в итогах")
    old, new = [], []
    for row in rows:
        if row["split"] == "control":
            continue
        base = previous[row["id"]]
        for field in ("query", "expected_verdict", "split", "category"):
            if base[field] != row[field]:
                raise ValueError("Задачи для сравнения не совпадают")
        old.append(base)
        new.append(row)
    control = [r for r in rows if r["split"] == "control"]
    changed = [r for r in rows if r["category"] == "invalid"]
    errors = [r for r in rows if not r["success"]]
    return "\n".join([
        "## Повторная проверка изменённых маршрутов",
        "",
        f"Версия 5c0796c. После разбора ошибок повторно запущено {len(new)} из 40 задач двух категорий. "
        f"Модель {measured['model']}, тот же hybrid. Дополнительные положительные примеры — {len(control)}. "
        "Эти 40 задач входят в итоговую сотню один раз, девять контролей исключены. "
        "Остальные категории измерялись отдельно на той же версии. "
        "Результаты старой версии на holdout уже были известны при исправлениях.",
        "",
        "| Группа | Первый прогон | После изменений | Все проверки после изменений |",
        "|---|---:|---:|---:|",
        *[f"| {label} | {correct([r for r in old if r['category']==k])} | "
          f"{correct([r for r in rows if r['category']==k])} | {rate(r['success'] for r in rows if r['category']==k)} |"
          for k,label in [("false","Ложные тезисы"),("invalid","Ошибочные доказательства"),
                          ("valid","Корректные доказательства"),("valid_claim","Верные утверждения")]],
        "",
        f"На совпадающих задачах было **{correct(old)}**, стало **{correct(new)}**. "
        f"Доля ложных принятий на них **{rate(r['verdict']=='ACCEPT' for r in new)}**. "
        f"Положительные контроли **{correct(control)}**. "
        f"Тип дефекта совпал с шаблоном в **{rate(r['checks']['defect'] for r in changed)}** случаев.",
        "",
        f"Скептик охватил все шаги в {rate(r['steps']>0 and r['steps']==r['reviewed'] and not r['review_error'] for r in rows)} разборов. "
        f"Повторных запусков графа внутри решения — {sum(bool(r['revisions']) for r in rows)}. "
        f"Вызовов модели по учтённым запускам {sum(r['model_calls'] for r in rows)}, "
        f"известно {sum(r['tokens'] or 0 for r in rows)} токенов по {sum(r['tokens'] is not None for r in rows)} задачам. "
        f"Попыток с ограничением частоты вне этих итогов — {len(measured.get('rate_limited', []))}.",
        "",
        "На false-20 старая версия приняла неверный тезис и отнесла его к проверке доказательства. "
        "После исправления маршрута и подсказки проверять вырожденные точки система привела пример "
        "f(x) = x³. Обратная функция не имеет конечной производной в нуле. "
        "Это проверка конкретной исправленной ошибки.",
        "",
        "Промежуточный опыт на 746bdc7 прерван ограничением частоты запросов после 10 записей. "
        "На нём обнаружилось смешение ошибок автора с ошибками рецензента. "
        "[Промежуточные измерения](review-contrast.json) · [Повторная проверка](review-final.json)",
        "",
        "В invalid-07 найдено расхождение односторонних пределов с записью x<0. "
        "Шаблон ожидал корень слова «левый» или «отрицательный». Автоматический балл сохранён.", "",
        "Расхождения в повторной проверке — " + (", ".join(
            f"{r['id']} ({r['decision_code'] or r['verdict']}, {', '.join(k for k,v in r['checks'].items() if not v)})"
            for r in errors) or "нет") + ".", "",
    ])


if __name__ == "__main__":
    original = json.loads((ROOT / "five-agents.json").read_text())
    report = json.loads((ROOT / "full-final.json").read_text())
    base = json.loads((ROOT / "baseline-ce24a5d.json").read_text())
    measured = json.loads((ROOT / "review-final.json").read_text())
    if len(report["results"]) != 100:
        raise SystemExit("Прогон ещё не завершён")
    for run in (original, report):
        if len(set(r["id"] for r in run["results"])) != 100:
            raise ValueError("Повтор ID или неполный прогон")
    def labels(run):
        return {r["id"]: (r["query"], r["split"], r["expected_verdict"]) for r in run["results"]}
    if labels(original) != labels(report):
        raise ValueError("Разные задания")
    (ROOT / "five-agents.md").write_text(summary(report, base, original, measured))

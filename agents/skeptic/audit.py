"""Структурные проверки рецензии без обращения к эталонной разметке."""


def coverage_error(ids, checked, findings):
    if len(set(ids)) != len(ids):
        return "Повторяются номера шагов доказательства."
    if set(checked) != set(ids) or len(checked) != len(ids):
        return "Перепроверь все шаги. В checked_steps укажи ровно по одному разу " + ", ".join(ids)
    if any(f["step_id"] not in {*ids, "global"} for f in findings):
        return "Замечание ссылается на отсутствующий шаг."
    return ""


def review_error(review, ids, task):
    error = coverage_error(ids, review.checked_steps, [f.model_dump() for f in review.findings])
    if error:
        return error
    if bool(review.counterexample) != (review.scope != "none"):
        return "Согласуй область контрпримера с его наличием."
    if review.scope == "original" and review.assessment == "ACCEPT":
        return "Проверь противоречие между ACCEPT и контрпримером к исходному тезису."
    if review.assessment == "REJECT":
        if task == "check_proof":
            if not review.original_defect:
                return "Укажи первый неверный переход пользователя и причину в original_defect."
        elif not (review.scope == "original" and review.premise_check and review.conclusion_failure):
            return "Для REJECT обоснуй исходные условия и нарушение вывода или воздержись."
    return ""


def independent_payload(state):
    # Не подсказываем оценку Доказателя и не дублируем весь черновик.
    payload = {k: state.get(k) for k in ("query", "task_type", "plan", "checks",
                                        "issues", "warnings", "retrieved_chunks")}
    payload["proof"] = {k: v for k, v in state.get("proof", {}).items() if k != "assessment"}
    return payload

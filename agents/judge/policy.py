"""Какие основания требуются для окончательного вердикта."""


def objections(state, decision):
    verdict = decision.get("verdict")
    if verdict not in {"ACCEPT", "REJECT"}:
        return []
    reasons = []
    if state.get("review_verdict") != verdict:
        reasons.append("Нет согласованной оценки Скептика и Судьи по исходной задаче")
    original = state.get("counterexample_scope") == "original"
    if verdict == "ACCEPT":
        if original:
            reasons.append("Не разрешено противоречие с контрпримером")
        if state.get("proof", {}).get("assessment") == "REJECT":
            reasons.append("Вывод Доказателя противоречит принятию исходного тезиса")
    else:
        if state.get("task_type") == "check_proof":
            if state.get("proof", {}).get("assessment") == "ACCEPT":
                reasons.append("Доказатель признал корректным отклонённое решение")
            if not state.get("original_defect", "").strip():
                reasons.append("Не указан ошибочный переход исходного доказательства")
        elif not original or not all((state.get(k) or "").strip() for k in
                                     ("counterexample", "premise_check", "conclusion_failure")):
            reasons.append("Нет разбора исходных условий и нарушения вывода контрпримером")
        if not decision.get("rejection_basis", "").strip():
            reasons.append("Судья не обосновал отклонение независимо")
    return reasons

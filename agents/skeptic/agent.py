"""
Skeptic / Red-Team Agent (Степан Иванов: Critique & Counterexamples).
Реализует глубокий критический аудит математических доказательств:
1. Поиск скрытых логических скачков (Logical Gaps) и неоговоренных предпосылок.
2. Проверка граничных условий (замкнутость отрезков, непрерывность vs дифференцируемость).
3. Построение патологических контрпримеров при ослаблении условий теоремы.
4. Оценка критичности уязвимостей для передачи Судье и Prover Subgraph.
"""
import json
import re
from typing import Dict, Any, List, Optional
from core.state import State
from core.llm import get_gigachat_llm
from agents.skeptic.prompts import REVIEW
from agents.skeptic.submission import SubmissionReview, PROMPT, as_review
from agents.skeptic.audit import review_error, independent_payload
from core.contracts import ask, Review
from agents.skeptic.catalog import get_catalog_counterexample


def _parse_skeptic_json(raw_text: str) -> Optional[Dict[str, Any]]:
    """Парсит структурированный JSON из ответа модели."""
    clean_text = raw_text.strip()
    match = re.search(r"```(?:json)?\s*(\{.*?\})\s*```", clean_text, re.DOTALL)
    if match:
        clean_text = match.group(1)
    else:
        start = clean_text.find("{")
        end = clean_text.rfind("}")
        if start != -1 and end != -1 and end > start:
            clean_text = clean_text[start:end+1]

    try:
        data = json.loads(clean_text)
        if isinstance(data, dict):
            return data
    except Exception:
        pass
    return None


def skeptic_node(state: State) -> Dict[str, Any]:
    """
    Узел Скептика (Member 3 — Степан Иванов):
    Проводит Red-Team тестирование доказательства Prover и формирует контрпримеры.
    """
    payload = independent_payload(state)
    ids = [step["id"] for step in payload["proof"].get("steps", [])]
    reset = dict(premise_check="", conclusion_failure="", original_defect="", review_error="",
                 review_retried=False, review_verdict="INCONCLUSIVE")
    if state.get("proof_unavailable") or state.get("repair_failed") or any(
            r.get("failure_kind") == "technical" for r in state.get("checks", [])):
        return dict(critique_unavailable=True, findings=[], checked_steps=[], logical_gaps=[],
                    counterexample="", counterexample_scope="none", **reset,
                    con_evidence="Независимая проверка пропущена до получения проверяемого решения.")
    try:
        model = get_gigachat_llm(0.1)
        for attempt in range(2):
            reset["review_retried"] = bool(attempt)
            try:
                if state.get("task_type") == "check_proof":
                    review = as_review(ask(model, SubmissionReview, PROMPT, payload))
                else:
                    review = ask(model, Review, REVIEW, payload)
                error = review_error(review, ids, state.get("task_type"))
            except ValueError:
                error = "Верни все обязательные поля формата и согласуй вердикт с найденной ошибкой."
            if not error:
                break
            payload["format_feedback"] = error
        else:
            reset["review_error"] = error
            return dict(**reset, critique_unavailable=True, findings=[], checked_steps=[],
                        logical_gaps=[], counterexample="", counterexample_scope="none", con_evidence=error)
    except Exception as exc:
        reset["review_error"] = type(exc).__name__
        example = get_catalog_counterexample(state["query"])
        gaps, text = [], ""
        if example.get("keywords"):
            gaps = example["gaps"]
            text = f"Контрпример при ослаблении условия: {example['formula']}. {example['explanation']}"
        return dict(**reset, critique_unavailable=True, findings=[], checked_steps=[], logical_gaps=gaps,
                    counterexample=text, counterexample_scope="weakened" if text else "none",
                    con_evidence="Независимая проверка недоступна. " + text)
    lines = [f"{f.step_id} ({f.severity}) {f.reason} → {f.correction}" for f in review.findings]
    details = [review.original_defect, review.counterexample, review.premise_check, review.conclusion_failure]
    return dict(review_verdict=review.assessment, review_retried=bool(attempt), review_error="",
                original_defect=review.original_defect, premise_check=review.premise_check,
                conclusion_failure=review.conclusion_failure, critique_unavailable=False, logical_gaps=lines,
                findings=[f.model_dump() for f in review.findings], checked_steps=review.checked_steps,
                counterexample=review.counterexample, counterexample_scope=review.scope,
                con_evidence="\n\n".join(filter(None, [review.summary, *lines, *details])))

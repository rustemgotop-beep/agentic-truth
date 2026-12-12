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
    payload = {k: state.get(k) for k in ("query", "task_type", "plan", "proof", "checks",
                                        "issues", "warnings", "pro_evidence", "retrieved_chunks")}
    if state.get("proof_unavailable") or state.get("repair_failed") or any(
            r.get("failure_kind") == "technical" for r in state.get("checks", [])):
        return dict(critique_unavailable=True, findings=[], checked_steps=[], logical_gaps=[],
                    counterexample="", counterexample_scope="none", review_verdict="INCONCLUSIVE",
                    con_evidence="Независимая проверка пропущена до получения проверяемого решения.")
    try:
        review = ask(get_gigachat_llm(0.2), Review, REVIEW, payload)
    except Exception:
        example = get_catalog_counterexample(state["query"])
        gaps, text = [], ""
        if example.get("keywords"):
            gaps = example["gaps"]
            text = f"Контрпример при ослаблении условия: {example['formula']}. {example['explanation']}"
        return dict(critique_unavailable=True, findings=[], checked_steps=[], logical_gaps=gaps,
                    counterexample=text, counterexample_scope="weakened" if text else "none",
                    con_evidence="Независимая проверка недоступна. " + text)
    lines = [f"{f.step_id} ({f.severity}) {f.reason} → {f.correction}" for f in review.findings]
    return dict(review_verdict=review.assessment, critique_unavailable=False, logical_gaps=lines,
                findings=[f.model_dump() for f in review.findings], checked_steps=review.checked_steps,
                counterexample=review.counterexample, counterexample_scope=review.scope,
                con_evidence="\n\n".join([review.summary, *lines, review.counterexample]))

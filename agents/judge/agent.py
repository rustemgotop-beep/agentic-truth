"""Арбитраж с явным отказом при недостатке данных."""
import json
import math
import re

from agents.judge.prompts import JUDGE_PROMPT
from core.config import config
from core.llm import get_gigachat_llm
from core.state import State


def _unknown(reason):
    return dict(verdict="INCONCLUSIVE", confidence_score=0.0, review_summary=reason)


def _parse_judge_json(raw_text: str) -> dict:
    text = re.sub(r"^\s*```(?:json)?\s*|\s*```\s*$", "", raw_text)
    try:
        data = json.loads(text)
        score = data["confidence_score"]
        if (data["verdict"] in ("ACCEPT", "REVISE", "REJECT", "INCONCLUSIVE")
                and type(score) in (int, float) and math.isfinite(score) and 0 <= score <= 1
                and isinstance(data["review_summary"], str) and data["review_summary"].strip()):
            return data
    except (ValueError, KeyError, TypeError, OverflowError):
        pass
    return _unknown("Судья не вернул корректное заключение.")


def judge_node(state: State) -> dict:
    iteration = state.get("iteration", 1)
    proof = state.get("pro_evidence", "")
    audit = state.get("sympy_result", "")
    critique = state.get("con_evidence", "")
    try:
        answer = (JUDGE_PROMPT | get_gigachat_llm()).invoke({
            "query": state.get("query", ""), "iteration": iteration,
            "assumptions": "\n".join(state.get("assumptions", [])),
            "pro_evidence": proof, "sympy_result": audit, "con_evidence": critique,
            "context": state.get("context_text", ""),
        })
        data = _parse_judge_json(getattr(answer, "content", str(answer)))
    except Exception:
        data = _unknown("Независимая оценка судьи недоступна.")

    verdict, score = data["verdict"], data["confidence_score"]
    summary = data["review_summary"]
    for key in ("flaws", "recommendations"):
        details = data.get(key)
        if details:
            summary += "\n" + (", ".join(map(str, details)) if isinstance(details, list) else str(details))

    if state.get("sympy_status") == "failed" and verdict != "REJECT":
        verdict, score = "REVISE", min(score, 0.5)
        summary += "\nСимвольная проверка завершилась ошибкой."
    elif verdict == "ACCEPT" and (score < 0.8 or not proof.strip() or state.get("proof_unavailable")
                                  or not critique.strip() or state.get("critique_unavailable")):
        verdict, score = "INCONCLUSIVE", 0.0
        summary += "\nНедостаточно данных для принятия ответа."
    if verdict == "REVISE" and iteration >= config.max_research_iterations:
        verdict = "INCONCLUSIVE"
        summary += "\nЛимит доработок исчерпан. Замечания остаются открытыми."

    return {
        "verdict": verdict, "confidence_score": score, "judge_feedback": summary,
        "final_answer": f"## {verdict}\n\n{summary}\n\n{proof}\n\n{audit}\n\n{critique}",
    }


def judge_router(state: State) -> str:
    retry = state.get("verdict") == "REVISE" and state.get("iteration", 1) < config.max_research_iterations
    return "retry" if retry else "finish"

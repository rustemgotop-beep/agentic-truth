"""Арбитраж с явным отказом при недостатке данных."""
import json
import math
import re

from agents.judge.prompts import JUDGE
from core.contracts import ask, Decision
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
    steps = state.get("proof", {}).get("steps", [])
    ids = {s["id"] for s in steps}
    payload = {k: state.get(k) for k in ("query", "task_type", "plan", "proof", "checks",
                                        "issues", "findings", "con_evidence", "retrieved_chunks",
                                        "counterexample_scope", "iteration")}
    try:
        data = ask(get_gigachat_llm(), Decision, JUDGE, payload).model_dump()
    except Exception:
        data = _unknown("Независимая оценка судьи недоступна.")

    verdict = data["verdict"]
    score = data["confidence_score"]
    summary = data["review_summary"] + " " + data.get("recommendations", "")
    blockers = list(state.get("issues", []))
    critical = [f for f in state.get("findings", []) if f["severity"] == "critical"]
    blockers.extend(f["step_id"] + " — " + f["reason"] for f in critical)
    if state.get("sympy_status") == "failed":
        blockers.append("Ошибка вычисления")
    if ids != set(state.get("checked_steps", [])):
        blockers.append("Проверены не все шаги")
    unavailable = (not steps or not proof.strip() or state.get("proof_unavailable")
                   or not critique.strip() or state.get("critique_unavailable"))
    if verdict == "ACCEPT" and state.get("counterexample_scope") == "original" and state.get("counterexample"):
        blockers.append("Не разрешено противоречие с контрпримером")
    if verdict == "REJECT" and state.get("task_type") != "check_proof":
        if state.get("counterexample_scope") != "original" or not state.get("counterexample", "").strip():
            blockers.append("Нет проверенного контрпримера к исходному утверждению")
    if verdict in ("ACCEPT", "REJECT") and (unavailable or score < 0.8):
        verdict, score = "INCONCLUSIVE", 0.0
        summary += " Недостаточно оснований."
    if blockers and (not unavailable or state.get("sympy_status") == "failed"):
        verdict, score = "REVISE", min(score, 0.5)
        summary += "\n" + "\n".join(blockers)
    if verdict == "REVISE" and (iteration >= config.max_research_iterations or state.get("variant") == "E"):
        verdict = "INCONCLUSIVE"
        summary += "\nЛимит ревизий исчерпан."
    targets = {f["step_id"] for f in critical} | {msg.split(" ")[0] for msg in blockers}
    targets &= ids
    for step in steps:
        if targets.intersection(step["depends_on"]):
            targets.add(step["id"])
    route = data.get("route", "repair")
    if route == "repair" and not targets:
        route = "replan"
    history = state.get("history", []) + [dict(iteration=iteration, verdict=verdict,
        feedback=summary, plan=state.get("plan", {}), proof=state.get("proof", {}),
        route=route, source_ids=[c.get("id") for c in state.get("retrieved_chunks", [])],
        checks=state.get("checks", []),
        findings=state.get("findings", []), repair_ids=sorted(targets))]
    return dict(verdict=verdict, confidence_score=score, judge_feedback=summary,
                history=history, repair_ids=sorted(targets), route=route,
                final_answer=f"## {verdict}\n\n{summary}\n\n{proof}\n\n{audit}\n\n{critique}")


def judge_router(state: State) -> str:
    if state.get("verdict") != "REVISE" or state.get("iteration", 1) >= config.max_research_iterations:
        return "finish"
    return state.get("route", "retry") if state.get("route") in ("repair", "retrieve") else "retry"

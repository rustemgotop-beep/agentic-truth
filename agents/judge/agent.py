"""Арбитраж с явным отказом при недостатке данных."""
import json
import math
import re

from agents.judge.prompts import JUDGE
from agents.judge.policy import objections
from agents.skeptic.audit import coverage_error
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
                                        "issues", "warnings", "review_verdict", "findings", "con_evidence", "retrieved_chunks",
                                        "counterexample_scope", "counterexample", "premise_check", "conclusion_failure",
                                        "original_defect", "iteration")}
    missing = coverage_error([s["id"] for s in steps], state.get("checked_steps", []),
                             state.get("findings", []))
    critical = [f for f in state.get("findings", []) if f["severity"] == "critical"]
    blockers = list(state.get("issues", []))
    blockers.extend(f["step_id"] + " — " + f["reason"] for f in critical)
    technical = any(r.get("failure_kind") == "technical" for r in state.get("checks", []))
    prior = state.get("history", [])
    limit = 1 if state.get("variant") == "E" else 2
    if state.get("task_type") in ("prove_theorem", "check_proof") and len(steps) >= 5 and limit > 1:
        limit = config.max_research_iterations
    if prior:
        limit = min(limit, prior[0].get("round_limit", limit))
    data = {}
    code, reason = "", ""
    if state.get("repair_failed"):
        code, reason = "repair_failed", "Исправление не прошло проверку формата. Сохранён предыдущий вариант."
    elif technical:
        code, reason = "tool_error", "SymPy не смог проверить запись выражения. Корректность вывода не установлена."
    elif not steps or not proof.strip() or state.get("proof_unavailable"):
        code, reason = "proof_unavailable", "Нет проверяемого доказательства."
    elif not critique.strip() or state.get("critique_unavailable") or missing:
        code, reason = "review_incomplete", "Независимая проверка не охватила все шаги."
    else:
        try:
            data = ask(get_gigachat_llm(), Decision, JUDGE, payload).model_dump()
        except Exception:
            code, reason = "judge_unavailable", "Независимая оценка судьи недоступна."

    verdict = data.get("verdict", "INCONCLUSIVE")
    score = data.get("confidence_score", 0.0)
    summary = (data.get("review_summary", "") + " " + data.get("recommendations", "")).strip()
    if state.get("sympy_status") == "failed" and not technical:
        blockers.append("Ошибка вычисления")
    blockers.extend(objections(state, data))

    if code:
        summary = reason
    elif blockers or verdict == "REVISE":
        reason = "; ".join(blockers) or data.get("recommendations") or summary
        code = "critical" if critical else "verification" if blockers else "judge_revision"
        verdict, score = "REVISE", min(score, 0.5)
        if blockers:
            summary = "\n".join(blockers + [data.get("recommendations", "")]).strip()
        if prior and (state.get("proof") == prior[-1].get("proof") or
                      len(blockers) >= len(prior[-1].get("blockers", []))):
            code, reason = "no_progress", "Исправление не уменьшило число замечаний или доказательство не изменилось."
            verdict = "INCONCLUSIVE"
        elif iteration >= limit:
            code, reason = "limit", "Лимит раундов исчерпан."
            verdict = "INCONCLUSIVE"
        if verdict == "INCONCLUSIVE":
            summary = reason + "\n" + summary
    elif verdict in ("ACCEPT", "REJECT") and score < 0.8:
        code, reason = "low_confidence", "Недостаточно уверенности для окончательного вердикта."
        verdict, score, summary = "INCONCLUSIVE", 0.0, reason
    else:
        code, reason = "concluded", summary
    decision = dict(decision_reason=reason, decision_code=code, round_limit=limit)
    targets = {f["step_id"] for f in critical} | {msg.split(" ")[0] for msg in blockers}
    targets &= ids
    for step in steps:
        if targets.intersection(step["depends_on"]):
            targets.add(step["id"])
    route = data.get("route", "repair")
    # При пропуске цели может потребоваться новый шаг. Адресная замена запрещает новые ID.
    if any(msg.startswith("Покрытие подцелей") for msg in blockers):
        route = "replan"
        targets.clear()
    # Целостные разборы перепроверяются полностью.
    if route == "repair" and (not targets or state.get("task_type") in {"check_proof", "find_counterexample"}):
        route = "replan"
    if verdict != "REVISE":
        route = "finish"
    history = prior + [dict(iteration=iteration, verdict=verdict, **decision,
        blockers=blockers, warnings=state.get("warnings", []),
        feedback=summary, plan=state.get("plan", {}), proof=state.get("proof", {}),
        route=route, source_ids=[c.get("id") for c in state.get("retrieved_chunks", [])],
        checks=state.get("checks", []),
        findings=state.get("findings", []), repair_ids=sorted(targets))]
    return dict(verdict=verdict, confidence_score=score, judge_feedback=summary, **decision,
                rejection_basis=data.get("rejection_basis", "") if verdict == "REJECT" else "",
                history=history, repair_ids=sorted(targets), route=route,
                final_answer=f"## {verdict}\n\n{summary}\n\n{proof}\n\n{audit}\n\n{critique}")


def judge_router(state: State) -> str:
    if state.get("verdict") != "REVISE" or state.get("iteration", 1) >= state.get("round_limit", 2):
        return "finish"
    return state.get("route", "retry") if state.get("route") in ("repair", "retrieve") else "retry"

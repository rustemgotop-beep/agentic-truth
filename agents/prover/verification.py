"""Детерминированные проверки. Математические переходы отдельно рассматривает Skeptic."""
import ast
from concurrent.futures import ThreadPoolExecutor

from agents.prover.schemas import Proof, ProofPlan, VerificationResult
from tools.sympy_verifier import SafeSymPyRunner


def check_step(step):
    calc = step.calculation
    if not calc:
        return VerificationResult(step_id=step.id, status="review", details="Проверяет Скептик")
    expression = SafeSymPyRunner.extract_code_line(calc.expression)
    ok, detail = SafeSymPyRunner.execute_expression(
        expression, expected=calc.expected, direction=calc.direction)
    if ok:
        tree = ast.parse(expression, mode="eval")
        # Сокращения могут скрывать исключённые точки. Проверка области остаётся явной.
        if any(isinstance(n, ast.BinOp) and isinstance(n.op, ast.Div) and not isinstance(n.right, ast.Constant)
               for n in ast.walk(tree)) and "limit" not in expression:
            detail += ". Проверить ненулевые знаменатели на указанной области"
            return VerificationResult(step_id=step.id, status="review", details=detail, code=expression)
    return VerificationResult(step_id=step.id, status="matched" if ok else "failed",
                              details=f"{detail} · область {calc.domain}", code=expression)


def verify(plan: ProofPlan, proof: Proof, chunks, symbolic=True):
    ids = {c["id"] for c in chunks if c.get("id")}
    seen, goals = set(), set()
    issues = list(plan.missing_assumptions) + list(proof.unresolved_goals)
    for step in proof.steps:
        if step.id in seen or set(step.depends_on) - seen:
            issues.append(f"{step.id} — повтор или неверная зависимость")
        if set(step.assumptions_used) - set(plan.given_assumptions):
            issues.append(f"{step.id} — добавлено условие")
        if set(step.source_ids) - ids:
            issues.append(f"{step.id} — неизвестный источник")
        if step.verification_type == "theorem_application" and not step.source_ids:
            issues.append(f"{step.id} — отсутствует ссылка на лемму")
        if step.verification_type == "symbolic" and not step.calculation:
            issues.append(f"{step.id} — отсутствует вычисление")
        seen.add(step.id)
        goals.add(step.goal)
    if goals != set(range(1, len(plan.subgoals) + 1)):
        issues.append("Покрытие подцелей не совпадает с планом")
    if not symbolic:
        return [], issues
    with ThreadPoolExecutor(max_workers=3) as pool:
        results = list(pool.map(check_step, proof.steps))
    issues.extend(f"{r.step_id} — {r.details}" for r in results if r.status == "failed")
    return [r.model_dump() for r in results], issues


def render(proof, chunks):
    refs = {c.get("id"): i for i, c in enumerate(chunks, 1)}
    lines = []
    for i, step in enumerate(proof.steps, 1):
        links = " ".join(f"[{refs.get(k, '?')}]" for k in step.source_ids)
        lines.append(f"**Шаг {i}** ({step.id}). {step.statement}\n\n{step.justification} {links}")
    if proof.counterexample:
        lines.append("**Контрпример** " + proof.counterexample)
    lines.append("### Вывод\n" + proof.conclusion)
    return "\n\n".join(lines)

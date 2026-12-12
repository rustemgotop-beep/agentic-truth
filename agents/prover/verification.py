"""Детерминированные проверки. Математические переходы отдельно рассматривает Skeptic."""
import ast
import re
from concurrent.futures import ThreadPoolExecutor

from agents.prover.schemas import Proof, ProofPlan, VerificationResult
from tools.sympy_verifier import SafeSymPyRunner


class Substitute(ast.NodeTransformer):
    def visit_Call(self, node):
        if not isinstance(node.func, ast.Attribute) or node.func.attr != "subs":
            return self.generic_visit(node)
        if (node.keywords or len(node.args) != 2 or not isinstance(node.args[0], ast.Name)
                or node.args[0].id not in set("xyztabc")
                or not isinstance(node.args[1], ast.Constant) or type(node.args[1].value) is not int):
            raise ValueError
        body = node.func.value
        for part in ast.walk(body):
            if isinstance(part, ast.Call) and not (isinstance(part.func, ast.Name)
                    and part.func.id in ("exp", "sin", "cos")):
                raise ValueError

        class Replace(ast.NodeTransformer):
            def visit_Name(self, name):
                return node.args[1] if name.id == node.args[0].id else name
        return Replace().visit(body)


def assumption_key(text):
    # Сохраняем знаки, порядок и границы интегрирования.
    text = re.sub(r"\$([^$]+)\$", r"\1", text.strip())
    text = re.sub(r"(?<=})\s+(?=\\[a-zA-Z])", "", text)
    # Нормализуем только точную запись принадлежности числовому множеству.
    membership = re.fullmatch(r"([a-zA-Z])\s*(?:∈|\\in)\s*(?:\\mathbb\{([ZQR])\}|([ℤℚℝ]))", text)
    if membership:
        variable, latex, unicode_set = membership.groups()
        return variable + "∈" + (unicode_set or dict(Z="ℤ", Q="ℚ", R="ℝ")[latex])
    return text.replace(r"\int", "∫").replace("−", "-").replace("₀", "_0").replace("¹", "^1")


def normalize(code):
    # e не входит в список переменных проверяющего процесса.
    code = re.sub(r"\be\b", "E", code)
    if ".subs" not in code:
        return code
    tree = Substitute().visit(ast.parse(code, mode="eval"))
    return ast.unparse(tree)


def check_step(step):
    calc = step.calculation
    if step.verification_type != "symbolic" or not calc:
        return VerificationResult(step_id=step.id, status="review", details="Проверяет Скептик")
    expression = SafeSymPyRunner.extract_code_line(calc.expression)
    expected = calc.expected
    # Разрешаем только подстановку целого числа в простую арифметику.
    try:
        expression = normalize(expression)
        expected = normalize(expected)
    except (ValueError, SyntaxError, RecursionError):
        expression, expected = calc.expression, calc.expected
    ok, detail = SafeSymPyRunner.execute_expression(
        expression, expected=expected, direction=calc.direction)
    if ok:
        tree = ast.parse(expression, mode="eval")
        # Сокращения могут скрывать исключённые точки. Проверка области остаётся явной.
        if any(isinstance(n, ast.BinOp) and isinstance(n.op, ast.Div) and not isinstance(n.right, ast.Constant)
               for n in ast.walk(tree)) and "limit" not in expression:
            detail += ". Проверить ненулевые знаменатели на указанной области"
            return VerificationResult(step_id=step.id, status="review", details=detail, code=expression)
    if ok and (expression != calc.expression or expected != calc.expected):
        detail += " · запись выражения нормализована"
    failure = None
    if not ok:
        mismatch = ("Вычислено ", "Наборы решений различаются", "Односторонние пределы различаются",
                    "Сравнение вернуло False")
        failure = "mismatch" if any(msg in detail for msg in mismatch) else "technical"
    return VerificationResult(step_id=step.id, status="matched" if ok else "failed", failure_kind=failure,
                              details=f"{detail} · область {calc.domain}", code=expression)


def verify(plan: ProofPlan, proof: Proof, chunks, symbolic=True):
    ids = {c["id"] for c in chunks if c.get("id")}
    given = set(map(assumption_key, plan.given_assumptions))
    lemmas = set(map(assumption_key, plan.required_lemmas)) - {assumption_key(plan.claim)}
    seen, goals = set(), set()
    issues = list(plan.missing_assumptions) + list(proof.unresolved_goals)
    for step in proof.steps:
        if step.id in seen or set(step.depends_on) - seen:
            issues.append(f"{step.id} — повтор или неверная зависимость")
        # Лемма требует проверки применимости Скептиком, не становится данным условием.
        allowed = given | lemmas if step.verification_type == "theorem_application" else given
        if set(map(assumption_key, step.assumptions_used)) - allowed:
            issues.append(f"{step.id} — добавлено условие вне списка given_assumptions")
        if set(step.source_ids) - ids:
            issues.append(f"{step.id} — неизвестный источник")

        if step.verification_type == "symbolic" and not step.calculation:
            issues.append(f"{step.id} — отсутствует вычисление")
        seen.add(step.id)
        goals.add(step.goal)
    expected = set(range(1, len(plan.subgoals) + 1))
    if goals != expected:
        issues.append(f"Покрытие подцелей не совпадает с планом. Пропущены {sorted(expected - goals)}, "
                      f"лишние номера {sorted(goals - expected)}")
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

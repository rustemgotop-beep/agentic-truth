"""Подмножество натуральной арифметики. Никогда не исполняем ввод как Lean."""
import os
import re
import shutil
import subprocess
from pathlib import Path
from tempfile import TemporaryDirectory

LOCAL = Path(__file__).resolve().parents[1] / ".venv/lean-4.19.0-darwin_aarch64/bin/lean"
TEMPLATES = {
    "a+b=b+a": ("∀ a b : Nat, a + b = b + a", "exact Nat.add_comm"),
    "a*b=b*a": ("∀ a b : Nat, a * b = b * a", "exact Nat.mul_comm"),
    "(a+b)+c=a+(b+c)": ("∀ a b c : Nat, (a + b) + c = a + (b + c)", "exact Nat.add_assoc"),
    "a*(b+c)=a*b+a*c": ("∀ a b c : Nat, a * (b + c) = a * b + a * c", "exact Nat.mul_add"),
    "a+0=a": ("∀ a : Nat, a + 0 = a", "exact Nat.add_zero"),
    "a<a+1": ("∀ a : Nat, a < a + 1", "exact Nat.lt_succ_self"),
}


def binary():
    return os.getenv("LEAN_BIN") or (str(LOCAL) if LOCAL.is_file() else shutil.which("lean"))


def translate(query):
    if len(query) > 160:
        return None
    text = re.sub(r"^(?:lean|проверь|докажи)\s*:\s*", "", query.strip(), flags=re.I)
    if re.search(r"[0-9]\s+[0-9]", text):
        return None
    text = re.sub(r"\s+", "", text).replace("×", "*").replace("≤", "<=").replace("≥", ">=")
    if text in TEMPLATES:
        return TEMPLATES[text]
    # Разрешаем только короткие сравнения сумм и произведений без деления и вычитания.
    side = r"[0-9]{1,3}(?:[+*][0-9]{1,3}){0,3}"
    match = re.fullmatch(f"({side})(<=|>=|=|<|>)({side})", text)
    if not match:
        return None
    left, op, right = match.groups()
    op = {"<=": "≤", ">=": "≥"}.get(op, op)
    return f"({left} : Nat) {op} ({right} : Nat)", "decide"


def verify(query):
    task = translate(query)
    if not task:
        return {"status": "unsupported"}
    executable = binary()
    if not executable:
        return {"status": "unavailable"}
    goal, tactic = task
    attempts = [("proved", goal)]
    if tactic == "decide":
        attempts.append(("disproved", f"¬ ({goal})"))
    try:
        with TemporaryDirectory() as work:
            for status, proposition in attempts:
                code = f"theorem checked : {proposition} := by {tactic}\n#print axioms checked\n"
                result = subprocess.run([executable, "--stdin", "-j1"], input=code, cwd=work,
                                        text=True, capture_output=True, timeout=12, check=False,
                                        env={k: os.environ[k] for k in ("PATH", "HOME", "ELAN_HOME") if k in os.environ})
                if result.returncode == 0 and "does not depend on any axioms" in result.stdout:
                    return dict(status=status, goal=goal, code=code)
    except (OSError, subprocess.TimeoutExpired):
        return {"status": "unavailable"}
    return {"status": "error"}


def formal_node(state):
    return {"lean": verify(state["query"])}


def formal_decision(state):
    check = state["lean"]
    verdict, explanation = {
        "proved": ("ACCEPT", "Lean доказал утверждение для натуральных чисел."),
        "disproved": ("REJECT", "Lean доказал отрицание утверждения для натуральных чисел."),
        "unsupported": ("INCONCLUSIVE", "Формат вне поддерживаемого фрагмента Lean."),
        "unavailable": ("INCONCLUSIVE", "Lean недоступен или истекло время проверки."),
        "error": ("INCONCLUSIVE", "Lean не подтвердил утверждение или его отрицание."),
    }[check["status"]]
    proof = explanation + ("\n\n```lean\n" + check["code"] + "```" if "code" in check else "")
    return dict(verdict=verdict, judge_feedback=explanation, pro_evidence=proof, task_type="formal",
                final_answer=f"## {verdict}\n\n{proof}", sympy_status="skipped", iteration=1)

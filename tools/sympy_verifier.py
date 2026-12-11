"""Вычисления для отдельных шагов и иллюстративных примеров."""
import json
from core.topics import topic
from pathlib import Path
import subprocess
import sys

from tools.sympy_worker import SecurityError, SymPyASTValidator, parse


class SafeSymPyRunner:
    @staticmethod
    def extract_code_line(raw_text):
        code = raw_text.strip()
        if code.startswith("```") and code.endswith("```"):
            code = "\n".join(code.splitlines()[1:-1]).strip()
        return code

    @classmethod
    def execute_expression(cls, expr_code, *, raise_on_error=False, expected=None, direction="both"):
        try:
            code = cls.extract_code_line(expr_code)
            parse(code)
            proc = subprocess.run(
                [sys.executable, "-I", str(Path(__file__).with_name("sympy_worker.py"))],
                input=json.dumps([code, expected, direction]), text=True, capture_output=True, timeout=8, check=True,
                env={"PYTHONIOENCODING": "utf-8", "OPENBLAS_NUM_THREADS": "1"},
            )
            ok, result = json.loads(proc.stdout)
            if not ok:
                raise ValueError(result)
            return True, result
        except (ValueError, SyntaxError, NameError, RecursionError, OSError, subprocess.SubprocessError) as exc:
            if raise_on_error:
                raise
            return False, f"{type(exc).__name__}: {exc}"


EXAMPLES = {
    "больцано": "sp.solve(x - (a+b)/2, x)",
    "ролл": "sp.solve(sp.diff((x-a)*(b-x), x), x)",
    "лагранж": "sp.solve(sp.diff(x**2, x) - (a+b), x)",
    "первый замечательный предел": "sp.limit(sp.sin(x)/x, x, 0)",
    "sin(x)/x": "sp.limit(sp.sin(x)/x, x, 0)",
    "ньютон": "sp.integrate(x**2, (x, a, b))",
    "грин": "sp.integrate(2, (x, 0, 1), (y, 0, 1))",
    "тейлор": "sp.series(sp.exp(x), x, 0, 4)",
}


def run_model_verification(query: str, proposed_code: str = "") -> dict:
    code = proposed_code or next((v for k, v in EXAMPLES.items() if topic(k) == topic(query)), "")
    if not code:
        return dict(code="", result="", status="skipped", report="Нет подходящего примера SymPy.")
    ok, result = SafeSymPyRunner.execute_expression(code)
    code = SafeSymPyRunner.extract_code_line(code)
    label = "Вычисление" if proposed_code else "Учебный пример"
    report = (f"{label} `{code}` дало `{result}`. Общая теорема требует отдельного обоснования."
              if ok else f"Проверка не пройдена. {result}")
    return dict(code=code, result=result, status="success" if ok else "failed", report=report)

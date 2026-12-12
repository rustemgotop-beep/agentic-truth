import re
import unittest
import tests
from agents.tester.suite import FULL_CASES
from rag.corpus import MATH_SEED_CORPUS
from tools.sympy_verifier import SafeSymPyRunner


class TestAudit(unittest.TestCase):
    def test_absolute_value_questions_are_intact(self):
        for case in FULL_CASES:
            if case["category"] == "invalid":
                self.assertTrue(case["query"].endswith("."))
                self.assertIsNone(re.search(case["pattern"], ""))
                if case["id"] in {"invalid-02", "invalid-07"}:
                    self.assertIn("|x|", case["query"])
                    self.assertNotIn("x|", case["pattern"])

    def test_important_hypotheses(self):
        cards = {d["id"]: d for d in MATH_SEED_CORPUS}
        self.assertNotIn(r"\iff", cards["leibniz_series"]["latex_formula"])
        self.assertIn("непустого", cards["banach_fixed_point"]["content"])
        self.assertIn("внешняя", cards["ostrogradsky_gauss"]["content"])
        self.assertIn("min", cards["darboux_theorem"]["latex_formula"])

    def test_calculation_labels(self):
        codes = ["diff(x**2,x)", "diff(sin(x),x)", "diff(x**3+x,x)", "limit(sin(x)/x,x,0)",
                 "limit((x**2-1)/(x-1),x,1)", "limit((1-cos(x))/x**2,x,0)", "integrate(x**2,(x,0,1))",
                 "integrate(sin(x),(x,0,pi))", "integrate(x**3,(x,-1,1))", "diff(exp(x**2),x)"]
        rows = [c for c in FULL_CASES if c["category"] == "calc"]
        for code, row in zip(codes, rows, strict=True):
            with self.subTest(case=row["id"]):
                ok, details = SafeSymPyRunner.execute_expression(code, expected=row["answer"])
                self.assertTrue(ok, details)

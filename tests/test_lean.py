import unittest
from unittest.mock import patch
import tests
from tools.lean_verifier import TEMPLATES, binary, verify
from main import graph
from agents.tester.benchmark import run_benchmark_suite


class TestLean(unittest.TestCase):
    def test_unsupported_is_not_a_rejection(self):
        for text in ("Lean: sin(x)=x", "Lean: 1/2=0", "Lean: 1 2=12", "Lean: 1=1\n#eval 5"):
            with patch("tools.lean_verifier.subprocess.run") as run:
                result = graph.invoke(dict(query=text))
                self.assertEqual(result["verdict"], "INCONCLUSIVE")
                self.assertEqual(result["lean"]["status"], "unsupported")
                run.assert_not_called()

    def test_missing_and_failed_lean(self):
        with patch("tools.lean_verifier.binary", return_value=None):
            self.assertEqual(verify("1=1")["status"], "unavailable")
        with patch("tools.lean_verifier.binary", return_value="lean"), patch(
                "tools.lean_verifier.subprocess.run") as run:
            run.return_value.returncode = 1
            self.assertEqual(verify("1=2")["status"], "error")
            self.assertEqual(run.call_count, 2)

    @unittest.skipUnless(binary(), "Нужен Lean 4")
    def test_real_kernel(self):
        cases = [dict(query="Lean: 2+3*4=14", expected_verdict="ACCEPT"),
                 dict(query="Lean: 3*5<=14", expected_verdict="REJECT"),
                 dict(query="Lean: x/0=0", expected_verdict="INCONCLUSIVE")]
        result = run_benchmark_suite(graph, cases)
        self.assertEqual(result["metrics"]["pass_rate"], 100)
        self.assertEqual(result["metrics"]["model_calls"], 0)

    @unittest.skipUnless(binary(), "Нужен Lean 4")
    def test_natural_number_templates(self):
        for claim in TEMPLATES:
            with self.subTest(claim=claim):
                self.assertEqual(verify(claim)["status"], "proved")

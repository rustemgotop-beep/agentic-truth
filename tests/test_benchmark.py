import unittest
import tests  # Настраивает автономный режим при discovery без -t .
from unittest.mock import Mock, patch

from agents.tester import run_benchmark_suite, BENCHMARK_CASES
from main import graph


class TestEvaluationHarness(unittest.TestCase):
    def test_wrong_verdict_tool_and_source_are_counted(self):
        fake = Mock()
        fake.invoke.return_value = dict(verdict="ACCEPT", sympy_status="success", sympy_code="sp.diff(x,x)",
                                        retrieved_chunks=[{"id": "wrong"}])
        case = dict(id="wrong", query="q", expected_verdict="REJECT", expected_tool="solve", expected_source="right")
        report = run_benchmark_suite(fake, cases=[case])
        self.assertEqual(report["metrics"]["false_accept_count"], 1)
        self.assertEqual(report["metrics"]["source_hit_rate"], 0)
        self.assertEqual(report["metrics"]["tool_match_rate"], 0)
        self.assertFalse(report["results"][0]["success"])

    def test_offline_suite_reports_abstentions_and_checks_sources(self):
        with patch("core.llm.config", gigachat_credentials=""):
            report = run_benchmark_suite(graph)
        metrics = report["metrics"]
        self.assertEqual(metrics["total_cases"], len(BENCHMARK_CASES))
        self.assertEqual(metrics["inconclusive_count"], len(BENCHMARK_CASES))
        self.assertEqual(metrics["false_accept_count"], 0)
        self.assertEqual(metrics["demo_tool_rate"], 100)
        self.assertEqual(metrics["tool_match_rate"], 0)
        self.assertEqual(metrics["source_hit_rate"], 100)
        self.assertLess(metrics["verdict_accuracy"], 100)
        self.assertIn("INCONCLUSIVE", report["report_markdown"])

    def test_errors_and_unlabelled_tasks(self):
        fake = Mock()
        fake.invoke.side_effect = RuntimeError
        report = run_benchmark_suite(fake, cases=[{"query": "q", "expected_verdict": "ACCEPT"}])
        self.assertEqual(report["metrics"]["error_count"], 1)
        self.assertEqual(report["metrics"]["verdict_accuracy"], 0)
        self.assertIsNone(report["metrics"]["source_hit_rate"])
        self.assertEqual(run_benchmark_suite(fake, cases=[])["results"], [])

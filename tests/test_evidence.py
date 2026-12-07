import unittest
from unittest.mock import patch
from langchain_core.runnables import RunnableLambda
from agents.prover.evidence import build_evidence
from agents.skeptic.agent import skeptic_node
from main import graph


class TestEvidence(unittest.TestCase):
    def test_only_explicit_references(self):
        result = build_evidence(dict(query="q", retrieved_chunks=[{}, {}]),
                                "Шаг 1. Текст [2].\nШаг 2. Вывод [9].\n### Литература\n[1]")
        self.assertEqual(result["metadata"]["cited_sources"], [2])
        self.assertEqual(sum(n["id"].startswith("Step_") for n in result["nodes"]), 2)

    def test_empty_review_is_valid(self):
        model = RunnableLambda(lambda _: '{"gaps":[],"summary":"Замечаний нет"}')
        with patch("agents.skeptic.agent.get_gigachat_llm", return_value=model):
            out = skeptic_node({"query": "Ролль"})
        self.assertFalse(out["critique_unavailable"])
        self.assertEqual(out["logical_gaps"], [])

    def test_unfamiliar_claim_never_receives_template_proof(self):
        with patch("core.llm.config", gigachat_credentials=""):
            out = graph.invoke({"query": "Докажи, что каждая непрерывная функция дифференцируема"})
        self.assertEqual(out["verdict"], "INCONCLUSIVE")
        self.assertEqual(out["retrieved_chunks"][0]["id"], "continuous_nondifferentiable")
        self.assertIn("левое разностное отношение", out["pro_evidence"])
        self.assertTrue(out["proof_unavailable"])
        self.assertEqual(out["sympy_status"], "skipped")

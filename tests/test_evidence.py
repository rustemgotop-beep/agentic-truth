from tests.samples import PLAN, draft
import unittest
import tests  # Настраивает автономный режим при discovery без -t .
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
        model = RunnableLambda(lambda _: '{"checked_steps":[],"findings":[],"summary":"Замечаний нет"}')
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

    def test_revision_receives_feedback_and_stops_without_approval(self):
        import json
        from contextlib import ExitStack

        attempts = []

        def prover(prompt):
            text = prompt.to_string()
            if "Разбери математическую" in text:
                return PLAN
            attempts.append(text)
            return draft()

        def judge(prompt):
            return json.dumps(dict(verdict="REVISE", confidence_score=0.6,
                                   review_summary="Проверить границу", recommendations="Обосновать переход"))

        responses = {
            "orchestrator": lambda _: '{"sub_queries":["Ролль"]}',
            "prover": prover,
            "skeptic": lambda _: '{"checked_steps":["s1"],"findings":[{"step_id":"s1","severity":"critical","reason":"Пропущено условие","correction":"уточнить"}],"summary":"Пробел"}',
            "judge": judge,
        }
        with ExitStack() as stack:
            for role, respond in responses.items():
                stack.enter_context(patch(f"agents.{role}.agent.get_gigachat_llm",
                                          return_value=RunnableLambda(respond)))
            result = graph.invoke({"query": "Теорема Ролля"})
        self.assertEqual(len(attempts), 2)
        self.assertIn("только заменяемые шаги", attempts[-1])
        self.assertEqual(len(result["history"]), 2)
        for detail in ("Пропущено условие", "Обосновать переход", "Черновик"):
            self.assertIn(detail, attempts[-1])
        self.assertEqual(result["iteration"], 2)
        self.assertEqual(result["verdict"], "INCONCLUSIVE")
        self.assertEqual(result["proof_graph"]["metadata"]["cited_sources"], [1])

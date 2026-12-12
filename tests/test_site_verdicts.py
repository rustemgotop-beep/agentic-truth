import json
import unittest
from unittest.mock import patch

import tests
from agents.prover.agent import prover_subgraph, verify_steps
from agents.prover.direct import calculation_query, sine_limit
from main import graph
from tests.samples import PLAN, draft
from tests.test_rounds import ACCEPT, reply


class SiteVerdictTests(unittest.TestCase):
    query = r"Вычисли предел $\lim_{x\to 0}\frac{\sin 3x}{x}$ и объясни каждый шаг."

    @patch("agents.judge.agent.get_gigachat_llm", return_value=ACCEPT)
    @patch("agents.skeptic.agent.get_gigachat_llm", return_value=reply(
        assessment="ACCEPT", checked_steps=["s1", "s2", "s3", "s4"], findings=[], summary="Верно"))
    def test_limit_with_explanation(self, skeptic, judge):
        out = graph.invoke(dict(query=self.query))
        self.assertEqual((out["verdict"], out["iteration"]), ("ACCEPT", 1))
        self.assertEqual(out["checks"][-1]["status"], "matched")
        self.assertEqual(out["proof"]["conclusion"], "3")
        skeptic.assert_called_once()
        judge.assert_called_once()

    def test_signed_factor_and_no_unreviewed_accept(self):
        out = graph.invoke(dict(query=self.query.replace("3x", "(-5x)")))
        self.assertEqual(out["proof"]["conclusion"], "-5")
        self.assertEqual(out["sympy_status"], "success")
        self.assertEqual(out["verdict"], "INCONCLUSIVE")

    def test_no_partial_matches(self):
        for old, new in [("3x", "3x+1"), ("3x", "0x"), ("{x}$", "{x^2}$"),
                         ("0}", "1}"), ("объясни каждый шаг", "вычисли производную")]:
            self.assertIsNone(sine_limit(self.query.replace(old, new)))
        self.assertEqual(calculation_query("Вычисли x и y"), "Вычисли x и y")

    @patch("agents.prover.agent.get_gigachat_llm", return_value=reply(
        expression="sp.diff(x**4,x)", expected="4*x**3", domain="R", justification="Правило степени"))
    def test_other_explained_calculation(self, model):
        out = prover_subgraph.invoke(dict(query="Вычисли производную x^4 и объясни каждый шаг.",
                                         task_type="verify_identity"))
        self.assertEqual(out["sympy_status"], "success")
        model.assert_called_once()

    def test_planned_lemma_only_at_application(self):
        plan = json.loads(PLAN)
        lemma = "У подобных треугольников соответствующие стороны пропорциональны."
        plan["required_lemmas"] = [lemma]
        proof = json.loads(draft())
        step = proof["steps"][0]
        step.update(verification_type="theorem_application", assumptions_used=[lemma], source_ids=[])
        state = dict(plan=plan, proof=proof)
        result = verify_steps(state)
        self.assertFalse(result["issues"])
        self.assertEqual(result["checks"][0]["status"], "review")
        self.assertTrue(result["warnings"])
        step["verification_type"] = "logical"
        self.assertTrue(verify_steps(state)["issues"])
        step["verification_type"] = "theorem_application"
        plan["claim"] = lemma
        self.assertTrue(verify_steps(state)["issues"])

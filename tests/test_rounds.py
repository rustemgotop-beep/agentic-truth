import json
import unittest
from unittest.mock import patch

import tests
from fastapi.testclient import TestClient
from langchain_core.runnables import RunnableLambda

from agents.judge.agent import judge_node, judge_router
from agents.prover.agent import verify_steps, synthesize_proof_node
from agents.prover.direct import power_limit
from agents.tester.metrics import compute_evaluation_metrics
from backend.app import create_app
from tests.samples import PLAN, draft


def reply(**fields):
    return RunnableLambda(lambda _: json.dumps(fields))


ACCEPT = reply(verdict="ACCEPT", confidence_score=.95, review_summary="Проверено")


class RoundTests(unittest.TestCase):
    def setUp(self):
        ids = [f"s{i}" for i in range(1, 6)]
        self.state = dict(query="Тезис", task_type="prove_theorem", iteration=1,
                          pro_evidence="Текст", con_evidence="Отзыв", checked_steps=ids, review_verdict="ACCEPT",
                          proof=dict(steps=[dict(id=k, depends_on=ids[:i]) for i,k in enumerate(ids)]),
                          issues=["s2 — пробел", "s4 — пробел"])

    @patch("agents.judge.agent.get_gigachat_llm", return_value=ACCEPT)
    def test_progress(self, _):
        first = judge_node(self.state)
        self.assertEqual(first["repair_ids"], ["s2","s3","s4","s5"])
        self.assertEqual(judge_router(first), "repair")
        second = judge_node(dict(self.state, history=first["history"], iteration=2,
                                 proof=dict(self.state["proof"], conclusion="Изменено"), issues=["s4 — пробел"]))
        self.assertEqual((second["verdict"], second["round_limit"]), ("REVISE", 3))
        third = judge_node(dict(self.state, history=second["history"], iteration=3, issues=[]))
        self.assertEqual((third["verdict"], third["route"]), ("ACCEPT", "finish"))

    @patch("agents.judge.agent.get_gigachat_llm", return_value=ACCEPT)
    def test_no_progress_or_limit(self, _):
        first = judge_node(self.state)
        second = judge_node(dict(self.state, history=first["history"], iteration=2))
        self.assertEqual((second["decision_code"], second["route"]), ("no_progress", "finish"))
        self.assertEqual(judge_node(dict(self.state, variant="E"))["decision_code"], "limit")
        self.assertEqual(judge_node(dict(self.state, task_type="verify_identity", iteration=2))["decision_code"], "limit")

    @patch("agents.judge.agent.get_gigachat_llm", return_value=ACCEPT)
    def test_review(self, llm):
        incomplete = judge_node(dict(self.state, checked_steps=[]))
        self.assertEqual(incomplete["decision_code"], "review_incomplete")
        llm.assert_not_called()
        self.assertEqual(judge_node(dict(self.state, issues=[], review_verdict="REJECT"))["verdict"], "REVISE")

    def test_citations_and_assumptions(self):
        plan = json.loads(PLAN)
        plan["given_assumptions"] = [r"$\int_0^1 x − y$"]
        proof = json.loads(draft(dict(expression="invalid", expected="x", domain="R")))
        step = proof["steps"][0]
        step.update(verification_type="theorem_application", assumptions_used=["∫₀¹ x - y"])
        state = dict(plan=plan, proof=proof)
        result = verify_steps(state)
        self.assertEqual(result["issues"], [])
        self.assertEqual(result["checks"][0]["status"], "review")
        self.assertEqual(len(result["warnings"]), 1)
        step.update(source_ids=["unknown"], assumptions_used=["∫₀¹ x + y"])
        self.assertEqual(len(verify_steps(state)["issues"]), 2)

    def test_substitution_and_mismatch(self):
        calc = dict(expression="(x*exp(x)).subs(x,1) - (x*exp(x)).subs(x,0)", expected="e", domain="R")
        def check():
            return verify_steps(dict(plan=json.loads(PLAN), proof=json.loads(draft(calc))))["checks"][0]
        self.assertEqual(check()["status"], "matched")
        calc.update(expected="0")
        self.assertEqual(check()["failure_kind"], "mismatch")
        calc.update(expression="x.subs(x,unknown())")
        self.assertEqual(check()["failure_kind"], "technical")

    @patch("agents.prover.agent.get_gigachat_llm", return_value=RunnableLambda(lambda _: draft()))
    def test_bad_revision(self, _):
        state = dict(self.state, revision=True, repair_ids=["s2"])
        update = synthesize_proof_node(state)
        self.assertNotIn("proof", update)
        self.assertEqual(judge_node(dict(state, **update))["decision_code"], "repair_failed")

    def test_metrics(self):
        metrics = compute_evaluation_metrics([dict(decision_code=k) for k in ("no_progress", "tool_error", None)])
        self.assertEqual((metrics["no_progress_count"], metrics["tool_error_count"]), (1, 1))

    @patch("agents.skeptic.agent.get_gigachat_llm", return_value=reply(
        assessment="ACCEPT", checked_steps=["s1"], findings=[], summary="Верно"))
    @patch("agents.judge.agent.get_gigachat_llm", return_value=ACCEPT)
    def test_direct_limit_sse(self, judge, skeptic):
        q = r"$\lim_{x\to 0} x^9$"
        self.assertIsNone(power_limit(q + " + 1"))
        with TestClient(create_app(database=":memory:", token=""), base_url="http://127.0.0.1:8000",
                        client=("127.0.0.1", 50000)) as client:
            url = "/api/v1/runs/" + client.post("/api/v1/runs", json={"query": q}).json()["id"]
            stream = client.get(url+"/events").text
            self.assertIn('"decision_code": "concluded"', stream)
            result = client.get(url).json()["result"]
        self.assertEqual(result["proof"]["conclusion"], "0")
        self.assertEqual(result["checks"][0]["status"], "matched")
        self.assertEqual(result["history"][0]["route"], "finish")
        self.assertEqual(result["verdict"], "ACCEPT")
        judge.assert_called_once()
        skeptic.assert_called_once()

class PlanAlignmentTests(unittest.TestCase):
    def test_premise_references_and_repeated_goal(self):
        plan = dict(json.loads(PLAN), given_assumptions=[r"$n \in \mathbb{Z}$"])
        proof = json.loads(draft())
        step = proof["steps"][0]
        step.update(assumptions_used=["given:1"], source_ids=[])
        proof["steps"].append(dict(step, id="s2", depends_on=["s1"], assumptions_used=["n ∈ ℤ"]))
        state = dict(query="Докажи делимость", task_type="prove_theorem", plan=plan)
        with patch("agents.prover.agent.get_gigachat_llm", return_value=reply(**proof)):
            state.update(synthesize_proof_node(state))
        self.assertEqual(state["proof"]["steps"][0]["assumptions_used"], plan["given_assumptions"])
        self.assertEqual(verify_steps(state)["issues"], [])
        for unknown in ("given:2", "n ∈ ℝ", "n > 0"):
            state["proof"]["steps"][0]["assumptions_used"] = [unknown]
            self.assertTrue(verify_steps(state)["issues"])

    @patch("agents.judge.agent.get_gigachat_llm", return_value=ACCEPT)
    def test_incomplete_plan_requires_full_draft_even_if_skeptic_accepts(self, _):
        plan = dict(json.loads(PLAN), subgoals=["Чётность", "Делимость на три"])
        proof = json.loads(draft())
        proof["steps"][0].update(source_ids=[], assumptions_used=["n>0"])
        state = dict(query="Тезис", task_type="prove_theorem", plan=plan, proof=proof,
                     pro_evidence="Решение", con_evidence="Верно", checked_steps=["s1"], review_verdict="ACCEPT")
        result = judge_node({**state, **verify_steps(state)})
        self.assertEqual((result["verdict"], result["route"], result["repair_ids"]), ("REVISE", "replan", []))
        self.assertIn("Пропущены [2]", result["judge_feedback"])

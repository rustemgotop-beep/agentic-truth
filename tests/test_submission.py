import json
import unittest
from unittest.mock import patch

import tests
from langchain_core.runnables import RunnableLambda
from agents.prover.submission import Submission, to_proof
from agents.prover.agent import prover_subgraph
from agents.judge.policy import objections


class SubmissionTests(unittest.TestCase):
    query = "Проверь доказательство. Из a=b получим a²=ab. Делим на a−b."
    step = dict(fragment="a²=ab", reasoning="Умножили на a", status="valid")

    def test_defect(self):
        analysis = Submission(complete=True, conclusion="Есть ошибка", transitions=[
            self.step, dict(fragment="Делим на a−b", reasoning="Деление на ноль", status="invalid")])
        proof = to_proof(self.query, analysis)
        self.assertEqual(proof.assessment, "REJECT")
        self.assertEqual(proof.steps[1].depends_on, ["s1"])
        self.assertEqual(proof.unresolved_goals, [])

    def test_unknown_and_fabricated_fragments(self):
        data = Submission(complete=False, conclusion="Неясно", transitions=[self.step])
        self.assertEqual(to_proof(self.query, data).assessment, "INCONCLUSIVE")
        data.transitions[0].fragment = "a=0"
        with self.assertRaises(ValueError):
            to_proof(self.query, data)

    def test_complete_submission(self):
        replies = iter(["{}", json.dumps(dict(transitions=[self.step], complete=True, conclusion="Верно"))])
        with patch("agents.prover.agent.get_gigachat_llm", return_value=RunnableLambda(lambda _: next(replies))):
            state = prover_subgraph.invoke(dict(query="Из a=b следует a²=ab.", task_type="check_proof"))
        self.assertEqual(state["proof"]["assessment"], "ACCEPT")
        self.assertFalse(state["issues"])
        self.assertTrue(objections(dict(state, review_verdict="REJECT", original_defect="ошибка"),
                                   dict(verdict="REJECT", rejection_basis="ошибка")))

    def test_analysis_objection_survives_conversion(self):
        from agents.skeptic.submission import SubmissionReview, as_review
        review = SubmissionReview(submission_verdict="REJECT", independent_reasoning="Деление на ноль",
                                  original_defect="Знаменатель нулевой",
                                  analysis_checks=[dict(step_id="s1", agrees_with_analysis=False,
                                                        reason="Рецензент пропустил ошибку")])
        self.assertEqual(as_review(review).findings[0].severity, "critical")
        review.submission_verdict = "ACCEPT"
        with self.assertRaises(ValueError):
            as_review(review)

    def test_claim_separates_hypotheses_from_contradiction(self):
        from agents.prover.claim import ClaimAnalysis, claim_proof
        result = ClaimAnalysis(assessment="REJECT", arguments=[dict(statement="Гипотеза",
                               justification="Проверена")], conclusion="Ложно", counterexample="Объект")
        self.assertTrue(claim_proof(result).unresolved_goals)
        result.contradiction = "Вывод нарушен"
        proof = claim_proof(result)
        self.assertEqual(proof.steps[-1].depends_on, ["s1", "s2"])
        self.assertFalse(proof.unresolved_goals)
        result.assessment = "ACCEPT"
        self.assertTrue(claim_proof(result).unresolved_goals)

    def test_claim_is_not_a_submitted_proof(self):
        from agents.orchestrator.agent import orchestrator_node
        answer = json.dumps(dict(task_type="check_proof", sub_queries=[], hypotheses=[]))
        with patch("agents.orchestrator.agent.get_gigachat_llm", return_value=RunnableLambda(lambda _: answer)):
            state = orchestrator_node(dict(query="Проверь утверждение. Ноль чётен.", variant="A"))
        self.assertEqual(state["task_type"], "find_counterexample")

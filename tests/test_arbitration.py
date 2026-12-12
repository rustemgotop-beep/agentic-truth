import json
import unittest
from unittest.mock import patch, Mock

import tests
from langchain_core.runnables import RunnableLambda

from agents.judge.agent import judge_node
from agents.orchestrator.agent import orchestrator_node
from agents.skeptic.agent import skeptic_node
from agents.tester.agent import TesterAgent
from backend.schemas import Result


class ArbitrationTests(unittest.TestCase):
    def setUp(self):
        self.state = dict(query="Все непрерывные функции дифференцируемы?", task_type="find_counterexample",
                          pro_evidence="Разбор", proof=dict(assessment="REJECT",
                          steps=[dict(id="s1", depends_on=[])]), iteration=1)
        self.review = dict(assessment="REJECT", checked_steps=["s1"], findings=[], summary="Опровергнуто",
                           scope="original", counterexample="|x|", premise_check="Непрерывна на R",
                           conclusion_failure="В нуле слева −1, справа +1")
        self.decision = dict(verdict="REJECT", confidence_score=.95, review_summary="Не везде",
                             rejection_basis="Односторонние производные модуля различны")

    def review_with(self, *answers):
        prompts = []
        def respond(prompt):
            prompts.append(prompt.to_string())
            return json.dumps(answers[len(prompts)-1])
        with patch("agents.skeptic.agent.get_gigachat_llm", return_value=RunnableLambda(respond)):
            out = skeptic_node(self.state)
        return out, prompts

    def judge(self, review, **fields):
        model = RunnableLambda(lambda _: json.dumps(dict(self.decision, **fields)))
        with patch("agents.judge.agent.get_gigachat_llm", return_value=model):
            return judge_node({**self.state, **review})

    def test_blind_assessment_and_bounded_retry(self):
        result, prompts = self.review_with(dict(self.review, checked_steps=[]), self.review)
        self.assertNotIn('"assessment": "REJECT"', prompts[0])
        self.assertIn("format_feedback", prompts[1])
        self.assertTrue(result["review_retried"])
        self.assertEqual(self.judge(result)["verdict"], "REJECT")

    def test_unsupported_reviews(self):
        for update in (dict(checked_steps=["s1","s1"]), dict(checked_steps=["s9"]),
                       dict(findings=[dict(step_id="s9", severity="minor", reason="?", correction="")]),
                       dict(scope="weakened"), dict(counterexample=""), dict(premise_check=""),
                       dict(conclusion_failure=""), dict(assessment="ACCEPT")):
            with self.subTest(update=update):
                bad = dict(self.review, **update)
                result, prompts = self.review_with(bad, bad)
                self.assertEqual(len(prompts), 2)
                self.assertTrue(result["critique_unavailable"])
                self.assertEqual(self.judge(result)["decision_code"], "review_incomplete")

    def test_rejection_requires_both_arguments(self):
        result, _ = self.review_with(self.review)
        self.assertEqual(self.judge(result, rejection_basis="")["verdict"], "REVISE")
        for update in (dict(counterexample_scope="weakened"), dict(premise_check=""),
                       dict(conclusion_failure=""), dict(review_verdict="INCONCLUSIVE")):
            self.assertEqual(self.judge(dict(result, **update))["verdict"], "REVISE")
        self.assertEqual(self.judge(result, confidence_score=.79)["decision_code"], "low_confidence")

    def test_error_belongs_to_submission(self):
        self.state.update(task_type="check_proof", query="Из x²=4 следует только x=2")
        reply = dict(submission_verdict="REJECT", independent_reasoning="Потерян корень",
                     analysis_checks=[dict(step_id="s1", agrees_with_analysis=True, reason="Разбор верен")],
                     original_defect="Отброшен отрицательный корень")
        result, _ = self.review_with(reply)
        decision = self.judge(result, rejection_basis="Подстановка −2 тоже даёт 4")
        self.assertEqual(decision["verdict"], "REJECT")
        self.assertFalse(decision["history"][0]["blockers"])
        self.assertEqual(self.judge(dict(result, original_defect=""))["verdict"], "REVISE")
        api = Result.model_validate(dict(self.state, **result, **decision) | {"proof": None})
        self.assertEqual(api.original_defect, reply["original_defect"])
        self.assertEqual(api.rejection_basis, decision["rejection_basis"])

    def test_unresolved_objection_prevents_acceptance(self):
        self.state["proof"]["assessment"] = "ACCEPT"
        review = dict(checked_steps=["s1"], findings=[], summary="Неясно", assessment="INCONCLUSIVE")
        result, _ = self.review_with(review)
        self.assertEqual(self.judge(result, verdict="ACCEPT")["verdict"], "REVISE")

    def test_no_credit_for_copying_error(self):
        graph = Mock()
        graph.invoke.return_value = dict(verdict="REJECT", pro_evidence="деление на нуль", con_evidence="нуль")
        case = dict(query="деление на нуль", expected_verdict="REJECT", pattern="нуль")
        result = TesterAgent(graph).run_benchmark(cases=[case])
        self.assertEqual(result["metrics"]["defect_match_rate"], 0)

    @patch("agents.orchestrator.agent.get_gigachat_llm")
    def test_missing_object(self, llm):
        self.assertEqual(orchestrator_node(dict(query="Посмотри на картинке."))["task_type"], "clarify")
        llm.assert_not_called()

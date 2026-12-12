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

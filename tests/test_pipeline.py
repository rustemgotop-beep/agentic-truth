import json
import re
import unittest
from unittest.mock import patch
import tests
from langchain_core.runnables import RunnableLambda
from langchain_gigachat.chat_models import GigaChat
from langgraph.checkpoint.memory import InMemorySaver

from agents.judge.agent import judge_node
from agents.prover.schemas import ProofPlan, Proof, DirectCalculation
from agents.prover.verification import verify
from agents.tester.suite import FULL_CASES
from agents.tester.experiments import experiment_graph
from agents.tester.benchmark import run_benchmark_suite
from core.contracts import ResearchPlan, Review, Decision
from main import build_main_graph
from rag.corpus import MATH_SEED_CORPUS
from tests.samples import PLAN, draft
from tools.sympy_verifier import SafeSymPyRunner


class Pipeline(unittest.TestCase):
    def test_provider_accepts_schema(self):
        for schema in ResearchPlan, Review, Decision, ProofPlan, Proof, DirectCalculation:
            GigaChat(credentials="placeholder").with_structured_output(
                schema, method="function_calling", include_raw=True)

    def test_dependencies_and_citations(self):
        proof = Proof.model_validate_json(draft())
        proof.steps[0].depends_on = ["s1"]
        proof.steps[0].assumptions_used = ["добавлено"]
        _, issues = verify(ProofPlan.model_validate_json(PLAN), proof, [])
        self.assertEqual(len(issues), 3)

    def test_domain_and_limits(self):
        execute = SafeSymPyRunner.execute_expression
        self.assertFalse(execute("sp.limit(sp.Abs(x)/x,x,0)", expected="1")[0])
        self.assertTrue(execute("sp.limit(sp.Abs(x)/x,x,0)", expected="-1", direction="left")[0])
        self.assertFalse(execute("sp.diff(x**3,x)", expected="2*x")[0])
        proof = Proof.model_validate_json(draft(dict(expression="x/x", expected="1", domain="R")))
        checks, _ = verify(ProofPlan.model_validate_json(PLAN), proof, [])
        self.assertEqual(checks[0]["status"], "review")

    def test_critical_step_propagates_to_descendants_only(self):
        evidence = dict(steps=[dict(id="s1", depends_on=[]), dict(id="s2", depends_on=[]),
                               dict(id="s3", depends_on=["s1"]), dict(id="s4", depends_on=["s3"])])
        data = dict(proof=evidence, checked_steps=["s1", "s2", "s3", "s4"],
                    pro_evidence="steps", con_evidence="review", iteration=1,
                    findings=[dict(step_id="s1", severity="critical", reason="разрыв")])
        model = RunnableLambda(lambda _: '{"verdict":"ACCEPT","confidence_score":1,"review_summary":"ok"}')
        with patch("agents.judge.agent.get_gigachat_llm", return_value=model):
            out = judge_node(data)
            self.assertEqual(out["repair_ids"], ["s1", "s3", "s4"])
            self.assertEqual(out["verdict"], "REVISE")
            self.assertEqual(judge_node(dict(data, variant="E"))["verdict"], "INCONCLUSIVE")
            self.assertNotEqual(judge_node(dict(data, findings=[], checked_steps=[]))["verdict"], "ACCEPT")

    def test_checkpoint_clarification(self):
        graph = build_main_graph(checkpointer=InMemorySaver())
        config = {"configurable": {"thread_id": "test"}}
        out = graph.invoke(dict(query="Посчитай предел."), config)
        self.assertTrue(out["clarification"])
        self.assertNotIn("proof", out)
        self.assertEqual(graph.get_state(config).values["verdict"], "INCONCLUSIVE")

    def test_suite_and_corpus_integrity(self):
        ids = {x["id"] for x in MATH_SEED_CORPUS}
        self.assertEqual(len(ids), len(MATH_SEED_CORPUS))
        for card in MATH_SEED_CORPUS:
            self.assertTrue(set(card.get("dependencies", [])) <= ids)
        self.assertEqual(len(set(c["id"] for c in FULL_CASES)), 100)
        self.assertEqual(sum(c["split"] == "holdout" for c in FULL_CASES), 20)
        self.assertEqual(sum(c["prover"] for c in FULL_CASES), 20)
        for case in FULL_CASES:
            if "expected_source" in case:
                self.assertIn(case["expected_source"], ids)
            if "pattern" in case:
                re.compile(case["pattern"])

    def test_all_variants_handle_abstention(self):
        for variant in "ABCDEF":
            report = run_benchmark_suite(experiment_graph(variant), [dict(query="Посчитай предел.")],
                                         variant=variant)
            self.assertEqual(report["metrics"]["inconclusive_count"], 1)
            self.assertIsNone(report["metrics"]["tokens"])

    def test_benchmark_checks_reference_result(self):
        case = dict(query="производная x²", expected_tool="diff", answer="2*x")
        def respond(state):
            return dict(verdict="ACCEPT", proof=json.loads(draft()), checks=[
                dict(step_id="s1", status="matched", code="sp.diff(x**3,x)")])
        m = run_benchmark_suite(RunnableLambda(respond), [case])["metrics"]
        self.assertEqual(m["tool_match_rate"], 100)
        self.assertEqual(m["answer_accuracy"], 0)

    def test_structured_client_round_trip_and_usage(self):
        from contextlib import ExitStack
        from langchain_core.messages import AIMessage
        from langchain_core.outputs import ChatGeneration, ChatResult
        from main import graph
        model = GigaChat(credentials="placeholder")
        answers = iter([
            (ResearchPlan, dict(task_type="verify_identity", sub_queries=[], hypotheses=[])),
            (ProofPlan, json.loads(PLAN)),
            (Proof, json.loads(draft(dict(expression="sp.diff(x**2,x)", expected="2*x", domain="R")))),
            (Review, dict(assessment="ACCEPT", checked_steps=["s1"], findings=[], summary="Вычисление корректно")),
            (Decision, dict(verdict="ACCEPT", confidence_score=.96, review_summary="Проверено")),
        ])

        def generate(*args, **kwargs):
            schema, data = next(answers)
            message = AIMessage(content="", tool_calls=[dict(name=schema.__name__, args=data, id="call")],
                                usage_metadata=dict(input_tokens=10, output_tokens=5, total_tokens=15))
            return ChatResult(generations=[ChatGeneration(message=message)])

        with ExitStack() as stack:
            stack.enter_context(patch.object(GigaChat, "_generate", side_effect=generate))
            for agent in ("orchestrator", "prover", "skeptic", "judge"):
                stack.enter_context(patch(f"agents.{agent}.agent.get_gigachat_llm", return_value=model))
            report = run_benchmark_suite(graph, [dict(query="Производная x²", expected_verdict="ACCEPT",
                                                      answer="2*x", expected_tool="diff")])
        self.assertTrue(report["results"][0]["success"], report["results"][0])
        self.assertEqual(report["metrics"]["model_calls"], 5)
        self.assertEqual(report["metrics"]["tokens"], 75)

    def test_direct_calculation(self):
        from agents.prover.agent import prover_subgraph
        responses = iter([json.dumps(dict(expression="sp.diff(x**3+5*x,x)", expected="3*x**2+5",
                                                 domain="R", justification="Правило суммы"))])
        with patch("agents.prover.agent.get_gigachat_llm", return_value=RunnableLambda(lambda _: next(responses))):
            out = prover_subgraph.invoke(dict(query="Вычисли производную x³+5x", task_type="verify_identity"))
        self.assertEqual(out["checks"][0]["status"], "matched")
        self.assertEqual(out["issues"], [])

    def test_placeholder_does_not_count_as_symbolic_check(self):
        proof = Proof.model_validate_json(draft(dict(expression="None", expected="None", domain="None")))
        checks, issues = verify(ProofPlan.model_validate_json(PLAN), proof, [])
        self.assertEqual(checks[0]["status"], "review")
        self.assertIn("s1 — отсутствует вычисление", issues)

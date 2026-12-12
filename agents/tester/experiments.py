"""Сравнение конфигураций на одинаковых задачах. По умолчанию без сети."""
import argparse
import json
from pathlib import Path
from unittest.mock import patch

from langchain_core.runnables import RunnableLambda
from agents.tester.benchmark import run_benchmark_suite
from agents.tester.suite import FULL_CASES
from core.contracts import Decision, ask
from core.llm import get_gigachat_llm
from rag import retrieve_multi_query_knowledge
from rag.retriever import MODES


def experiment_graph(variant):
    from main import graph
    from agents import orchestrator_node, prover_subgraph, skeptic_node
    from agents.orchestrator.agent import clarify

    def execute(state):
        if variant in ("A", "B"):
            chunks = []
            if variant == "B":
                _, chunks = retrieve_multi_query_knowledge([state["query"]], 3, mode=state["retrieval"])
            try:
                reply = ask(get_gigachat_llm(), Decision,
                            "Реши задачу с обоснованием в review_summary. Верный тезис или расчёт ACCEPT, "
                            "ложный тезис или неверное доказательство REJECT, нехватка данных INCONCLUSIVE.",
                            dict(query=state["query"], sources=chunks))
                return dict(verdict=reply.verdict, judge_feedback=reply.review_summary,
                            retrieved_chunks=chunks, confidence_score=reply.confidence_score)
            except Exception as exc:
                return dict(verdict="INCONCLUSIVE", retrieved_chunks=chunks, model_error=type(exc).__name__)
        if variant in ("E", "F"):
            return graph.invoke(state)
        state.update(orchestrator_node(state))
        if state["task_type"] == "clarify":
            return {**state, **clarify(state)}
        state.update(prover_subgraph.invoke(state))
        verdict = state["proof"].get("assessment", "INCONCLUSIVE")
        if variant == "D":
            state.update(skeptic_node(state))
            verdict = state.get("review_verdict", "INCONCLUSIVE")
        state["verdict"] = "INCONCLUSIVE" if state["issues"] or not state["proof"] else verdict
        return state

    return RunnableLambda(execute)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--live", action="store_true")
    parser.add_argument("--variants", nargs="+", choices=list("ABCDEF"), default=["F"])
    parser.add_argument("--split", choices=["all", "dev", "holdout", "prover"], default="dev")
    parser.add_argument("--retrieval", choices=MODES, default="hybrid")
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    cases = [c for c in FULL_CASES if args.split in ("all", c["split"]) or
             (args.split == "prover" and c["prover"])]
    from core.config import config
    from dataclasses import replace
    if not args.live:
        import os
        os.environ.update(LANGSMITH_TRACING="false", LANGCHAIN_TRACING_V2="false")
    if args.live and not config.gigachat_credentials:
        parser.error("Для --live нужен GIGACHAT_CREDENTIALS")
    reports = {}
    local = replace(config, tavily_api_key="", gigachat_credentials=config.gigachat_credentials if args.live else "")
    with patch("core.llm.config", local), patch("rag.retriever.config", local):
        for variant in args.variants:
            report = run_benchmark_suite(experiment_graph(variant), cases, variant=variant, retrieval=args.retrieval)
            reports[variant] = report
            print(variant, json.dumps(report["metrics"], ensure_ascii=False))
    if args.output:
        args.output.write_text(json.dumps(dict(live=args.live, split=args.split, retrieval=args.retrieval,
            reports=reports), ensure_ascii=False, indent=2), encoding="utf-8")


if __name__ == "__main__":
    main()

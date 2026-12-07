"""Сопоставление результата графа с независимой разметкой задач."""
import ast
import time

from agents.tester.dataset import BENCHMARK_CASES
from agents.tester.metrics import compute_evaluation_metrics, format_markdown_report


def _uses_tool(code, expected):
    try:
        nodes = ast.walk(ast.parse(code, mode="eval"))
    except SyntaxError:
        return False
    return any(isinstance(n, ast.Call) and
               (getattr(n.func, "id", None) or getattr(n.func, "attr", None)) == expected
               for n in nodes)


def run_benchmark_suite(graph, cases=None, max_cases=None):
    selected = BENCHMARK_CASES if cases is None else cases
    results = []
    for case in selected[:max_cases]:
        start = time.perf_counter()
        row = dict(id=case.get("id", str(len(results))), query=case["query"],
                   category=case.get("category", ""), expected_verdict=case.get("expected_verdict"),
                   expected_source=case.get("expected_source"), expected_tool=case.get("expected_tool"))
        try:
            out = graph.invoke({"query": case["query"]})
        except Exception as exc:
            out = {}
            row["error"] = type(exc).__name__
        chunks = out.get("retrieved_chunks", [])
        code = out.get("sympy_code", "")
        verdict = out.get("verdict", "ERROR")
        computed = out.get("sympy_status") == "success"
        checks = {}
        if row["expected_verdict"]:
            checks["verdict"] = verdict == row["expected_verdict"]
        if row["expected_source"]:
            checks["source"] = any(c.get("id") == row["expected_source"] for c in chunks)
        if row["expected_tool"]:
            checks["tool"] = computed and _uses_tool(code, row["expected_tool"])
        row.update(
            checks=checks, verdict=verdict, sympy_code=code, has_sympy=computed,
            sources_count=len(chunks), gaps_count=len(out.get("logical_gaps", [])),
            confidence_score=out.get("confidence_score", 0), iterations=out.get("iteration", 0),
            latency_sec=round(time.perf_counter() - start, 3),
            success=bool(checks) and all(checks.values()) and verdict != "ERROR"
                    and out.get("sympy_status") != "failed",
        )
        results.append(row)
    metrics = compute_evaluation_metrics(results)
    return dict(results=results, metrics=metrics, report_markdown=format_markdown_report(metrics, results))

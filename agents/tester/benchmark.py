"""Сопоставление результата графа с независимой разметкой задач."""
import ast
import time
import re
from langchain_core.callbacks import BaseCallbackHandler
from tools.sympy_verifier import SafeSymPyRunner


class Usage(BaseCallbackHandler):
    def __init__(self):
        self.calls = self.tokens = self.measured = 0

    def on_llm_start(self, serialized, prompts, **kwargs):
        self.calls += len(prompts)

    def on_llm_end(self, response, **kwargs):
        for batch in response.generations:
            info = getattr(batch[0].message, "usage_metadata", None) if batch and hasattr(batch[0], "message") else None
            if info and "total_tokens" in info:
                self.tokens += info["total_tokens"]
                self.measured += 1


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


def run_benchmark_suite(graph, cases=None, max_cases=None, *, variant="F", retrieval="hybrid"):
    selected = BENCHMARK_CASES if cases is None else cases
    results = []
    for case in selected[:max_cases]:
        start = time.perf_counter()
        row = dict(id=case.get("id", str(len(results))), query=case["query"],
                   category=case.get("category", ""), expected_verdict=case.get("expected_verdict"),
                   expected_source=case.get("expected_source"), expected_tool=case.get("expected_tool"))
        usage = Usage()
        try:
            out = graph.invoke(dict(query=case["query"], variant=variant, retrieval=retrieval),
                               config={"callbacks": [usage]})
        except Exception as exc:
            out = {}
            row["error"] = type(exc).__name__
        chunks = out.get("retrieved_chunks", [])
        code = out.get("sympy_code", "")
        verdict = out.get("verdict", "ERROR")
        computed = out.get("sympy_status") == "success"
        latency = time.perf_counter() - start
        checks = {}
        if row["expected_verdict"]:
            checks["verdict"] = verdict == row["expected_verdict"]
        if row["expected_source"]:
            checks["source"] = any(c.get("id") == row["expected_source"] for c in chunks)
        steps = out.get("proof", {}).get("steps", [])
        ids = {s["id"] for s in steps}
        sources = {c.get("id") for c in chunks}
        citations = [ref for s in steps for ref in s["source_ids"]]
        if row["expected_tool"]:
            matches = [r for r in out.get("checks", []) if r["step_id"] in ids and
                       r["status"] == "matched" and _uses_tool(r["code"], row["expected_tool"])]
            checks["tool"] = bool(matches)
            row["demo_tool"] = bool(out.get("proof_unavailable") and computed and _uses_tool(code, row["expected_tool"]))
            if "answer" in case:
                checks["answer"] = any(SafeSymPyRunner.execute_expression(
                    r["code"], expected=case["answer"])[0] for r in matches)
        if "pattern" in case:
            text = " ".join(out.get(k, "") for k in ("original_defect", "rejection_basis")) if variant == "F" else out.get("judge_feedback", "")
            checks["defect"] = verdict == "REJECT" and bool(re.search(case["pattern"], text, re.I))
        if case.get("category") == "missing":
            checks["clarified"] = bool(out.get("clarification"))
        if out.get("lean"):
            row["lean_status"] = out["lean"]["status"]
            checks["formal"] = (verdict, row["lean_status"]) in {
                ("ACCEPT", "proved"), ("REJECT", "disproved"), ("INCONCLUSIVE", "unsupported")}
        elif verdict == "ACCEPT" and variant in ("E", "F"):
            checks["review"] = bool(ids) and ids == set(out.get("checked_steps", [])) and not out.get("issues")
        row.update(variant=variant, retrieval=retrieval,
                   task_type=out.get("task_type"), review_verdict=out.get("review_verdict"),
                   assessment=out.get("proof", {}).get("assessment"),
                   review_retried=out.get("review_retried", False),
                   review_error=out.get("review_error", ""), scope=out.get("counterexample_scope"),
                   original_defect=out.get("original_defect", ""), rejection_basis=out.get("rejection_basis", ""),
                   first_verdict=next((h["verdict"] for h in out.get("history", [])), verdict),
                   retrieval_fallback=any("резервный TF-IDF" in c.get("origin", "") for c in chunks),
                   split=case.get("split"), model_calls=usage.calls,
                   tokens=usage.tokens if usage.measured == usage.calls and usage.calls else None,
                   issues=len(out.get("issues", [])), warning_count=len(out.get("warnings", [])),
                   decision_code=out.get("decision_code"),
                   symbolic_matched=sum(r["status"] == "matched" for r in out.get("checks", [])),
                   symbolic_attempts=sum(bool(r.get("code")) for r in out.get("checks", [])),
                   model_error=out.get("model_error"), steps=len(steps),
                   reviewed=len(ids.intersection(out.get("checked_steps", []))),
                   cited=len(citations), linked=sum(c in sources for c in citations),
                   revisions=max(0, out.get("iteration", 1)-1), proof_available=bool(steps),
                   source_rank=next((i for i,c in enumerate(chunks, 1)
                                     if c.get("id")==row["expected_source"]), None))

        row.update(
            checks=checks, verdict=verdict, sympy_code=code, has_sympy=computed,
            sources_count=len(chunks), gaps_count=len(out.get("logical_gaps", [])),
            confidence_score=out.get("confidence_score", 0), iterations=out.get("iteration", 0),
            latency_sec=round(latency, 3),
            success=bool(checks) and all(checks.values()) and verdict != "ERROR"
                    and out.get("sympy_status") != "failed",
        )
        results.append(row)
    metrics = compute_evaluation_metrics(results)
    return dict(results=results, metrics=metrics, report_markdown=format_markdown_report(metrics, results))

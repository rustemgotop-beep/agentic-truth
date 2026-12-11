"""Отмечаем только явные ссылки вида [1] внутри шага. Содержание ссылок требует проверки."""
import re


def build_evidence(state, proof):
    chunks = state.get("retrieved_chunks", [])
    status = state.get("sympy_status", "skipped")
    nodes = [
        dict(id="Claim", type="Claim", label=state["query"][:90]),
        dict(id="Assumptions", type="Evidence", label="Условия"),
        dict(id="Proof", type="Evidence", label="Разбор"),
        dict(id="SymPy", type="Verification", label=f"SymPy ({status})"),
    ]
    edges = [{"from": "Proof", "to": "Claim", "relation": "addresses"},
             {"from": "Assumptions", "to": "Proof", "relation": "conditions"}]
    if status == "success":
        edges.append({"from": "SymPy", "to": "Proof", "relation": "calculation"})
    for i, chunk in enumerate(chunks, 1):
        nodes.append(dict(id=f"Source_{i}", type="Source", label=f"[{i}] {chunk.get('source', '')}"[:95],
                          origin=chunk.get("origin", "")))
    cited = set()
    steps = []
    current = None
    for line in proof.splitlines():
        if re.match(r"^\s*(?:[-*]\s*)?\**шаг\s+\d+", line, re.I):
            current = len(steps)
            steps.append(line)
        elif line.lstrip().startswith("#"):
            current = None
        elif current is not None:
            steps[current] += "\n" + line
    for i, step in enumerate(steps, 1):
        key = f"Step_{i}"
        nodes.append(dict(id=key, type="Evidence", label=step.strip()[:100], text=step.strip()))
        edges.append({"from": key, "to": "Proof", "relation": "part_of"})
        for ref in sorted(set(re.findall(r"\[([1-9]\d{0,4})\]", step))):
            if int(ref) <= len(chunks):
                cited.add(int(ref))
                edges.append({"from": f"Source_{ref}", "to": key, "relation": "cited_in"})
    return dict(nodes=nodes, edges=edges, metadata=dict(
        query=state["query"], iteration=state.get("iteration", 1), sources_count=len(chunks),
        cited_sources=sorted(cited), status="verification_failed" if status == "failed" else "unverified"))


def structured_evidence(state):
    proof = state["proof"]
    graph = build_evidence(state, "")
    nodes, edges = graph["nodes"], graph["edges"]
    edges[:] = [edge for edge in edges if edge["relation"] != "calculation"]
    sources = {c.get("id"): i for i, c in enumerate(state.get("retrieved_chunks", []), 1)}
    cited = set()
    ids = {s["id"] for s in proof["steps"]}
    for step in proof["steps"]:
        key = step["id"]
        nodes.append(dict(id=key, type="Evidence", label=key + " · " + step["statement"][:90]))
        edges.append({"from": key, "to": "Proof", "relation": "part_of"})
        for dep in step["depends_on"]:
            if dep in ids:
                edges.append({"from": dep, "to": key, "relation": "requires"})
        for source in step["source_ids"]:
            if source in sources:
                cited.add(sources[source])
                edges.append({"from": f"Source_{sources[source]}", "to": key, "relation": "cited_in"})
        if step["assumptions_used"]:
            edges.append({"from": "Assumptions", "to": key, "relation": "uses"})
    for result in state["checks"]:
        if result["code"]:
            edges.append({"from": "SymPy", "to": result["step_id"], "relation": result["status"]})
    graph["metadata"].update(cited_sources=sorted(cited), issues=state["issues"])
    return graph

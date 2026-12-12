"""План, черновик, проверка и адресная ревизия доказательства."""
from typing import Dict, Any
from langgraph.graph import StateGraph, START, END
from core.state import State
from core.contracts import ask
from core.llm import get_gigachat_llm
from tools.sympy_verifier import run_model_verification
from agents.prover.offline import lesson, outline
from agents.prover.evidence import build_evidence, structured_evidence
from agents.prover.prompts import PLAN, DRAFT, SYMPY_CODE_PROMPT
from agents.prover.divisibility import residue_proof
from agents.prover.direct import calculation_query, power_limit, sine_limit, sine_proof
from agents.prover.claim import CLAIM, ClaimAnalysis, claim_plan, claim_proof
from agents.prover.submission import Submission, INSTRUCTION, submission_plan, to_proof
from agents.prover.schemas import ProofPlan, Proof, DirectCalculation, Calculation, ProofStep
from agents.prover.verification import verify, render
from rag import qdrant_store, retrieve_multi_query_knowledge


class ProverState(State, total=False):
    revision: bool


def decompose_conditions_node(state):
    query = state["query"]
    if state.get("task_type") == "check_proof":
        return dict(plan=submission_plan(query).model_dump(), assumptions=[], revision=False)
    if state.get("task_type") == "find_counterexample":
        return dict(plan=claim_plan(query).model_dump(), assumptions=[], revision=False)
    if state.get("task_type") == "prove_theorem" and state.get("iteration", 1) == 1:
        if result := residue_proof(query):
            plan, _ = result
            return dict(plan=plan.model_dump(), assumptions=plan.given_assumptions, revision=False)
    request = calculation_query(query).lower()
    direct_request = (state.get("task_type") == "verify_identity"
                      and request.startswith(("вычисли ", "найди производную ", "посчитай "))
                      and not any(mark in request for mark in (" и ", ";", "докажи", "обоснуй")))
    if (power_limit(query) or sine_limit(query) or direct_request) and state.get("iteration", 1) == 1:
        plan = ProofPlan(claim=query, given_assumptions=[], missing_assumptions=[],
                         strategy="Непрерывность многочлена" if power_limit(query) else "Прямое вычисление", required_lemmas=[], subgoals=[query])
        return dict(plan=plan.model_dump(), assumptions=[], revision=False)
    if state.get("route") == "repair" and state.get("proof") and state.get("repair_ids"):
        return {"revision": True}
    try:
        plan = ask(get_gigachat_llm(), ProofPlan, PLAN, {
            "query": query, "task": state.get("task_type"), "context": state.get("context_text"),
            "feedback": state.get("judge_feedback"), "hypotheses": state.get("hypotheses")})
        return dict(plan=plan.model_dump(), assumptions=plan.given_assumptions, revision=False)
    except Exception as exc:
        assumptions, _ = lesson(query)
        return dict(plan={}, assumptions=assumptions, revision=False, model_error=type(exc).__name__)


def retrieve_lemmas(state):
    chunks = list(state.get("retrieved_chunks", []))
    if state.get("variant") != "A" and not state.get("revision"):
        mode = state.get("retrieval", "hybrid")
        if chunks and mode in ("hybrid", "fusion", "minilm_rrf"):
            primary = qdrant_store.get_theorem_by_id(chunks[0].get("id")) or {}
            for key in primary.get("dependencies", [])[:3]:
                item = qdrant_store.get_theorem_by_id(key)
                if item and key not in {c.get("id") for c in chunks}:
                    chunks.append(dict(id=key, source=item["source"], content=item["content"],
                                       origin="Qdrant · опорная лемма"))
        for lemma in state["plan"]["required_lemmas"][:4]:
            if mode in ("semantic", "fusion", "minilm", "minilm_rrf"):
                _, matches = retrieve_multi_query_knowledge([lemma], max_total_chunks=1, mode=mode)
            else:
                matches = qdrant_store.search(lemma, top_k=1, min_score=0.15)
            for item in matches:
                if item["id"] not in {c.get("id") for c in chunks}:
                    chunks.append(dict(id=item["id"], source=item["source"], content=item["content"],
                                       origin=item.get("origin", "Qdrant · лемма")))
    return {"retrieved_chunks": chunks, "context_text": "\n".join(
        f"[{c.get('id')}] {c.get('content')}" for c in chunks)}


def draft_theorem(instruction, payload):
    """Ссылаемся на данные по индексу. Неизвестные условия остаются блокирующими."""
    plan = ProofPlan.model_validate(payload["plan"])
    refs = {f"given:{i}": value for i, value in enumerate(plan.given_assumptions, 1)}
    goals = dict(enumerate(plan.subgoals, 1))
    instruction += (
        " В assumptions_used используй только ключи из premise_ids, например given:1. "
        "Если условие не требуется, укажи []. Все дополнительные факты докажи в шагах, "
        "ссылки на них укажи в depends_on. Недоказанные предпосылки запиши в unresolved_goals. "
        "goal — ключ из goal_ids, а не порядковый номер шага. Несколько шагов могут иметь "
        "один goal. В полном решении должен встретиться каждый ключ goal_ids."
    )
    model = get_gigachat_llm(0.15)
    data = dict(payload, premise_ids=refs, goal_ids=goals)
    proof = ask(model, Proof, instruction, data)
    for step in proof.steps:
        step.assumptions_used = [refs.get(item, item) for item in step.assumptions_used]
    return proof


def synthesize_proof_node(state):
    payload = {key: state.get(key) for key in ("query", "task_type", "plan", "retrieved_chunks",
               "pro_evidence", "judge_feedback", "con_evidence", "proof", "repair_ids", "issues")}
    instruction = DRAFT
    if state.get("task_type") == "verify_identity":
        instruction += (" Для одиночного вычисления выполни операцию напрямую в шаге symbolic. "
                        "Используй diff для производной, integrate для интеграла, limit для предела. "
                        "Не вводи вспомогательные функции или новые символы. Объяснение запиши в justification.")
    if state.get("revision"):
        instruction += " Верни только заменяемые шаги repair_ids с прежними ID, новый вывод и остаток проблем."
    try:
        direct = power_limit(state["query"])
        if state.get("task_type") == "check_proof":
            model = get_gigachat_llm(0.1)
            for attempt in range(2):
                try:
                    analysis = ask(model, Submission, INSTRUCTION, payload)
                    proof = to_proof(state["query"], analysis)
                    break
                except ValueError:
                    if attempt:
                        raise
                    payload["format_feedback"] = ("Проверь формат Submission. Каждый fragment скопируй "
                                                  "дословно из query без изменения формул и пунктуации.")
        elif state.get("task_type") == "find_counterexample":
            proof = claim_proof(ask(get_gigachat_llm(0.1), ClaimAnalysis, CLAIM, payload))
        elif (factor := sine_limit(state["query"])) and state.get("iteration", 1) == 1:
            proof = sine_proof(factor)
        elif direct and state.get("iteration", 1) == 1:
            point, power = direct
            value = str(point**power)
            calc = Calculation(expression=f"sp.limit(x**{power}, x, {point})", expected=value, domain="R")
            step = ProofStep(id="s1", statement=f"{state['query']} = {value}", goal=1,
                             justification=f"Многочлен непрерывен на ℝ. Подставляем x = {point}.",
                             verification_type="symbolic", calculation=calc, depends_on=[],
                             assumptions_used=[], source_ids=[])
            proof = Proof(steps=[step], conclusion=value, unresolved_goals=[], assessment="ACCEPT")
        elif (state.get("task_type") == "verify_identity" and len(state["plan"]["subgoals"]) == 1
                and state["query"].lower().startswith(("вычисли", "найди производную", "посчитай"))
                and (not state.get("revision") or state["repair_ids"] == ["s1"])):
            result = ask(get_gigachat_llm(0.15), DirectCalculation,
                         "Вычисли запрошенную величину. В expression запиши один вызов SymPy "
                         "с исходным выражением, в expected только итоговое выражение Python. "
                         "Например sp.diff(x**3,x) и 3*x**2. Без присваиваний и LaTeX. Укажи область "
                         "и обоснуй решение. Если просят объяснить шаги, распиши каждый в justification. "
                         "Для двустороннего предела выбирай both.",
                         {k: payload[k] for k in ("query", "plan", "issues", "judge_feedback")})
            calc = Calculation.model_validate(result.model_dump(exclude={"justification", "assessment"}))
            step = ProofStep(id="s1", statement=f"{calc.expression} = {calc.expected} ({calc.domain})",
                             justification=result.justification, goal=1, verification_type="symbolic",
                             calculation=calc, depends_on=[], assumptions_used=[], source_ids=[])
            proof = Proof(steps=[step], conclusion=calc.expected, unresolved_goals=[], assessment=result.assessment)
        elif state.get("task_type") == "prove_theorem" and state.get("plan"):
            exact = residue_proof(state["query"]) if state.get("iteration", 1) == 1 else None
            proof = exact[1] if exact else draft_theorem(instruction, payload)
        else:
            proof = ask(get_gigachat_llm(0.15), Proof, instruction, payload)
        if state.get("revision"):
            fixed = {step.id: step for step in proof.steps}
            if set(fixed) != set(state["repair_ids"]) or len(fixed) != len(proof.steps):
                raise ValueError("Неверные ID исправлений")
            old = Proof.model_validate(state["proof"])
            proof.steps = [fixed.get(step.id, step) for step in old.steps]
        return dict(proof=proof.model_dump(), proof_unavailable=False, repair_failed=False, model_error="",
                    pro_evidence=render(proof, state.get("retrieved_chunks", [])))
    except Exception as exc:
        if state.get("revision") and state.get("proof"):
            return dict(model_error=type(exc).__name__, repair_failed=True)
        return dict(proof={}, proof_unavailable=True, model_error=type(exc).__name__)


def offline(state):
    query = state["query"]
    text = outline(query)
    chunks = state.get("retrieved_chunks", [])
    if not lesson(query)[1] and chunks:
        text += "\n\n**Ближайший материал [1]. Проверьте применимость.**\n\n" + chunks[0].get("content", "")
    check = run_model_verification(query) if state.get("variant") not in ("A", "B") else {}
    return dict(proof={}, pro_evidence=text, proof_unavailable=True, checks=[], issues=[],
                sympy_status=check.get("status", "skipped"), sympy_code=check.get("code", ""),
                sympy_result=check.get("report", ""))


def verify_steps(state):
    checks, issues = verify(ProofPlan.model_validate(state["plan"]), Proof.model_validate(state["proof"]),
                            state.get("retrieved_chunks", []), state.get("variant") not in ("A", "B"))
    warnings = [f"{s['id']} — нет ссылки, проверьте применимость леммы"
                for s in state["proof"]["steps"] if s["verification_type"] == "theorem_application"
                and not s["source_ids"]]
    if state.get("repair_failed"):
        issues.append("Не удалось применить исправление. Сохранён предыдущий вариант.")
    calculations = [r for r in checks if r["code"]]
    if state.get("task_type") == "verify_identity" and not calculations:
        issues.append("Вычислительная задача требует проверяемого выражения")
    status = "skipped"
    if calculations:
        status = ("failed" if any(r["status"] == "failed" for r in calculations)
                  else "review" if any(r["status"] == "review" for r in calculations) else "success")
    return dict(checks=checks, issues=issues, warnings=warnings, sympy_status=status,
                sympy_code="\n".join(r["code"] for r in calculations),
                sympy_result="\n".join(f"{r['step_id']} · {r['status']} · {r['details']}" for r in calculations))


def evidence(state):
    graph = structured_evidence(state) if state.get("proof") else build_evidence(state, state["pro_evidence"])
    return {"proof_graph": graph}


def build_prover_subgraph():
    workflow = StateGraph(ProverState)
    for node in (decompose_conditions_node, retrieve_lemmas, synthesize_proof_node, verify_steps, offline, evidence):
        workflow.add_node(node.__name__, node)
    workflow.add_edge(START, "decompose_conditions_node")
    workflow.add_conditional_edges("decompose_conditions_node", lambda s: "retrieve_lemmas" if s["plan"] else "offline")
    workflow.add_edge("retrieve_lemmas", "synthesize_proof_node")
    workflow.add_conditional_edges("synthesize_proof_node", lambda s: "verify_steps" if s["proof"] else "offline")
    workflow.add_edge("verify_steps", "evidence")
    workflow.add_edge("offline", "evidence")
    workflow.add_edge("evidence", END)
    return workflow.compile()


prover_subgraph = build_prover_subgraph()


def prover_node(state: State):
    return prover_subgraph.invoke(state)


def sympy_verification_node(state: State) -> Dict[str, Any]:
    """
    Узел 2: Символьная формальная верификация математических шагов через SymPy.
    """
    print("[Prover Subgraph | 2/3] Запуск формального аудита SymPy Tools...")
    llm = get_gigachat_llm(temperature=0.0)
    query = state["query"]

    try:
        reply = (SYMPY_CODE_PROMPT | llm).invoke({"query": query})
        code = getattr(reply, "content", str(reply))
    except Exception:
        check = run_model_verification(query)
    else:
        for attempt in range(3):
            if code.strip() == "SKIP":
                check = dict(code="", status="skipped", report="Символьное вычисление неприменимо.")
                break
            check = run_model_verification(query, code or " ")
            if check["status"] == "success" or attempt == 2 or "False" in check["result"]:
                break
            try:
                reply = llm.invoke(
                    f"Исправь выражение SymPy. Верни только код. Ошибка {check['result']}\n"
                    f"Предыдущий код: {code}\nИсходный запрос: {query}"
                )
                code = getattr(reply, "content", str(reply))
            except Exception:
                break
    return {"sympy_code": check["code"], "sympy_result": check["report"],
            "sympy_status": check["status"]}

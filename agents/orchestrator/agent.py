"""
Orchestrator / Coordinator Agent (Рустем Галеев: Task Planning & Multi-Query RAG).
Реализует координацию мультиагентной системы по теоретическому матанализу:
1. Классификация типа математической задачи (доказательство, поиск контрпримера, тождество).
2. Генерация математических подзапросов (Sub-queries) и рабочих гипотез (Hypotheses) по ТЗ.
3. Multi-Query RAG-поиск в векторной базе данных Qdrant со слиянием и дедупликацией первоисточников.
4. Управление итеративным циклом рефлексии (Self-Reflection Handling).
"""
from core.topics import topic
from agents.prover.direct import power_limit, sine_limit
import json
import re
from typing import Dict, Any, List
from core.state import State
from core.llm import get_gigachat_llm
from rag import retrieve_multi_query_knowledge
from agents.orchestrator.prompts import PLAN
from core.contracts import ask, ResearchPlan


def _parse_orchestrator_json(raw_text: str) -> Dict[str, Any]:
    """Извлекает и валидирует структурированный JSON из ответа модели."""
    clean_text = raw_text.strip()
    match = re.search(r"```(?:json)?\s*(\{.*?\})\s*```", clean_text, re.DOTALL)
    if match:
        clean_text = match.group(1)
    else:
        start = clean_text.find("{")
        end = clean_text.rfind("}")
        if start != -1 and end != -1 and end > start:
            clean_text = clean_text[start:end+1]

    try:
        return json.loads(clean_text)
    except Exception:
        return {}


def _generate_fallback_plan(query: str, iteration: int) -> Dict[str, Any]:
    """Детерминированная генерация подзапросов и гипотез на основе анализа ключевых концепций."""
    q_lower = query.lower()
    task_type = "prove_theorem"
    if "контрпример" in q_lower or "опроверг" in q_lower:
        task_type = "find_counterexample"
    elif "вычисли" in q_lower or "равенство" in q_lower:
        task_type = "verify_identity"

    sub_queries = [query]
    hypotheses = []

    if topic(query) == "rolle_theorem":
        sub_queries.extend([
            "Вторая теорема Вейерштрасса о достижении максимума и минимума",
            "Лемма Ферма о равенстве нулю производной в точке экстремума"
        ])
        hypotheses.append("Если функция постоянна, f'(x) = 0 тривиально; если нет — экстремум внутри отрезка дает нуль производной.")
    elif topic(query) == "lagrange_theorem":
        sub_queries.extend([
            "Теорема Ролля о нуле производной",
            "Теорема о конечном приращении вспомогательная секущая"
        ])
        hypotheses.append("Доказательство сводится к теореме Ролля для вспомогательной функции F(x) = f(x) - f(a) - k*(x - a).")
    elif "коши" in q_lower and "средн" in q_lower:
        sub_queries.extend([
            "Обобщенная теорема о среднем Коши",
            "Теорема Ролля о нуле производной"
        ])
        hypotheses.append("Сводится к теореме Ролля для линейной комбинации f(x) и g(x).")
    elif "тейлор" in q_lower:
        sub_queries.extend([
            "Формула Тейлора с остаточным членом в форме Лагранжа",
            "Многочлен Тейлора локальное полиномиальное приближение"
        ])
        hypotheses.append("Остаточный член выводится с помощью многократного интегрирования или теоремы Коши о среднем.")
    elif topic(query) == "first_remarkable_limit":
        sub_queries.extend([
            "Первый замечательный предел синус на дугу",
            "Теорема о зажатой функции двух милиционеров"
        ])
        hypotheses.append("Опирается на тригонометрическое неравенство cos(x) < sin(x)/x < 1 на интервале (0, pi/2).")
    elif topic(query) == "newton_leibniz":
        sub_queries.extend([
            "Формула Ньютона Лейбница определенный интеграл",
            "Теорема о дифференцировании интеграла по верхнему пределу"
        ])
        hypotheses.append("Интеграл от непрерывной функции выражается через разность значений любой первообразной.")

    return {
        "task_type": task_type,
        "hypotheses": hypotheses,
        "sub_queries": sub_queries,
        "plan_summary": f"План исследования для '{query}' сформирован на базе опорных лемм."
    }


def orchestrator_node(state: State) -> Dict[str, Any]:
    """
    Узел Координатора (Member 1 — Рустем Галеев):
    1. Классифицирует задачу.
    2. Генерирует подзапросы и гипотезы.
    3. Осуществляет Multi-Query RAG-поиск в Qdrant.
    4. Передает структурированный стейт в Prover Subgraph.
    """
    query = state["query"].strip()
    iteration = state.get("iteration", 0) + 1
    q = query.lower()
    reference = re.search(r"\b(вышеуказан\w*|выделенн\w*|указанн\w*|этот (пример|ряд|предел)|эту задачу|у неё|на картинке|из моего решения|второе неравенство|я выполнил)\b", q)
    bare = re.fullmatch(r"(вычисли|посчитай|найди) (предел|интеграл|производную)[.!?]?", q)
    if not q or bare or (reference and not re.search(r"[=+^()0-9]", q) and len(q.split()) < 12):
        return dict(query=query, iteration=iteration, task_type="clarify", sub_queries=[],
                retrieved_chunks=[], hypotheses=[], context_text="", clarification="Пришлите полную формулировку и исходное выражение.")
    if power_limit(query) and iteration == 1:
        return dict(query=query, iteration=1, task_type="verify_identity", sub_queries=[],
                    hypotheses=[], retrieved_chunks=[], context_text="", clarification="")
    try:
        plan = ask(get_gigachat_llm(), ResearchPlan, PLAN, {
            "query": query, "feedback": state.get("judge_feedback", "")}).model_dump()
    except Exception:
        plan = _generate_fallback_plan(query, iteration)
        if query.lower().startswith(("объясни", "что такое")):
            plan["task_type"] = "concept_explanation"
    if q.startswith(("проверь утверждение", "верно ли утверждение")) and plan["task_type"] != "clarify":
        plan["task_type"] = "find_counterexample"
    if q.startswith("проверь доказательство") and plan["task_type"] != "clarify":
        plan["task_type"] = "check_proof"
    if sine_limit(query) or (q.startswith(("вычисли ", "найди производную ", "посчитай ")) and plan["task_type"] != "clarify"):
        plan["task_type"] = "verify_identity"
    queries = list(dict.fromkeys([query] + plan["sub_queries"]))[:6]
    context, chunks = "", []
    if plan["task_type"] != "clarify" and state.get("variant") != "A":
        context, chunks = retrieve_multi_query_knowledge(queries, max_total_chunks=3,
                                                         mode=state.get("retrieval", "hybrid"))
    return dict(query=query, iteration=iteration, task_type=plan["task_type"],
                sub_queries=queries, hypotheses=plan["hypotheses"], context_text=context,
                clarification=plan.get("clarification", ""), retrieved_chunks=chunks)


def clarify(state):
    question = state.get("clarification") or "Уточните условие задачи."
    return dict(verdict="INCONCLUSIVE", judge_feedback=question, final_answer=question,
                pro_evidence=question, sympy_status="skipped", clarification=question)

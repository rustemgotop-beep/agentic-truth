from typing import TypedDict, List, Dict, Optional, Literal


class SourceChunk(TypedDict):
    id: str
    source: str
    content: str
    origin: str


class State(TypedDict, total=False):
    # Базовые поля (совместимость с изначальным контрактом)
    query: str
    lean: dict
    proof_unavailable: bool
    critique_unavailable: bool
    pro_evidence: str
    con_evidence: str
    final_answer: str

    # 1. Поля Orchestrator & RAG (Member 1 — Рустем Галеев)
    task_type: str
    iteration: int
    sub_queries: List[str]
    hypotheses: List[str]
    retrieved_chunks: List[SourceChunk]
    context_text: str

    # 2. Поля Prover Subgraph (Member 2 — Григорий)
    assumptions: List[str]
    sympy_code: str
    sympy_result: str
    sympy_status: Literal["success", "failed", "skipped", "review"]
    proof_graph: dict

    # 3. Поля Skeptic Agent (Member 3)
    logical_gaps: List[str]
    counterexample: Optional[str]

    # 4. Поля Judge Agent (Member 4)
    verdict: Literal["ACCEPT", "REVISE", "REJECT", "INCONCLUSIVE"]
    confidence_score: float
    judge_feedback: str

    plan: dict
    proof: dict
    checks: list[dict]
    issues: list[str]
    review_verdict: str
    premise_check: str
    conclusion_failure: str
    original_defect: str
    review_error: str
    review_retried: bool
    rejection_basis: str
    findings: list[dict]
    checked_steps: list[str]
    counterexample_scope: str
    repair_ids: list[str]
    warnings: list[str]
    repair_failed: bool
    decision_reason: str
    decision_code: str
    round_limit: int
    route: str
    history: list[dict]
    clarification: str
    variant: str
    model_error: str
    retrieval: str

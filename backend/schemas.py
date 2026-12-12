from datetime import datetime
from typing import Annotated, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, StringConstraints

from agents.prover.schemas import Proof, ProofPlan, VerificationResult
from core.contracts import Finding

Text = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=20000, pattern=r"^[^\x00]+$")]


class Input(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Start(Input):
    query: Text
    chat_id: UUID | None = None


class Title(Input):
    title: Text = Field(max_length=120)


class Source(BaseModel):
    id: str
    source: str
    content: str
    origin: str


class NewMaterial(Input):
    theorem: Text = Field(max_length=300)
    content: Text
    source: Text = Field(max_length=500)
    category: Text = Field(max_length=120)
    latex_formula: str = Field(default="", max_length=3000)
    tags: list[Annotated[str, StringConstraints(max_length=100)]] = Field(default_factory=list, max_length=30)


class Material(BaseModel):
    id: str
    theorem: str
    content: str
    source: str
    category: str
    latex_formula: str = ""
    tags: list[str] = []
    dependencies: list[str] = []
    page: int | None = None
    part: int | None = None


class Materials(BaseModel):
    items: list[Material]
    total: int


class Preview(BaseModel):
    items: list[Material]
    empty_pages: list[int]
    page_count: int


class Added(BaseModel):
    added: int


class Node(BaseModel):
    id: str
    label: str
    type: str


class Edge(BaseModel):
    from_: str = Field(alias="from")
    to: str
    relation: str


class Evidence(BaseModel):
    nodes: list[Node]
    edges: list[Edge]
    metadata: dict


class Round(BaseModel):
    decision_reason: str = ""
    decision_code: str = ""
    round_limit: int = 2
    blockers: list[str] = []
    warnings: list[str] = []
    iteration: int
    verdict: str
    feedback: str
    route: str
    source_ids: list[str]
    repair_ids: list[str]
    checks: list[VerificationResult]
    findings: list[Finding]
    plan: dict
    proof: dict


class Lean(BaseModel):
    status: Literal["proved", "disproved", "unsupported", "unavailable", "error"]
    goal: str | None = None
    code: str | None = None


class Result(BaseModel):
    decision_reason: str = ""
    decision_code: str = ""
    round_limit: int | None = None
    warnings: list[str] = []
    verdict: Literal["ACCEPT", "REJECT", "INCONCLUSIVE", "REVISE"]
    task_type: str
    final_answer: str
    pro_evidence: str = ""
    con_evidence: str = ""
    judge_feedback: str = ""
    confidence_score: float | None = None
    clarification: str = ""
    iteration: int = 1
    proof_unavailable: bool = False
    critique_unavailable: bool = False
    review_verdict: str = ""
    review_retried: bool = False
    original_defect: str = ""
    premise_check: str = ""
    conclusion_failure: str = ""
    rejection_basis: str = ""
    proof: Proof | None = None
    plan: ProofPlan | None = None
    proof_graph: Evidence | None = None
    lean: Lean | None = None
    retrieved_chunks: list[Source] = []
    assumptions: list[str] = []
    checks: list[VerificationResult] = []
    findings: list[Finding] = []
    checked_steps: list[str] = []
    issues: list[str] = []
    logical_gaps: list[str] = []
    counterexample: str | None = None
    counterexample_scope: str = "none"
    sympy_status: str = "skipped"
    sympy_result: str = ""
    sympy_code: str = ""
    history: list[Round] = []


class RunMetrics(BaseModel):
    latency_sec: float
    model_calls: int
    tokens: int | None
    retrieval: str
    retrieval_fallback: bool


class Run(BaseModel):
    id: UUID
    chat_id: UUID
    query: str
    status: Literal["queued", "running", "completed", "failed", "cancelled"]
    created_at: datetime
    finished_at: datetime | None
    result: Result | None
    metrics: RunMetrics | None
    error: str | None


class Chat(BaseModel):
    id: UUID
    title: str
    created_at: datetime
    updated_at: datetime


class Chats(BaseModel):
    items: list[Chat]
    total: int


class Conversation(Chat):
    runs: list[Run]


class Health(BaseModel):
    status: str
    model: str
    model_configured: bool
    lean_available: bool
    materials: int
    read_only: bool
    retrieval: str


class Metrics(BaseModel):
    total: int
    statuses: dict[str, int]
    verdicts: dict[str, int]
    avg_latency_sec: float | None
    p95_sec: float | None
    model_calls: int
    tokens: int | None
    token_runs: int
    revisions: int
    retrieval_fallbacks: int


class Reports(BaseModel):
    models: dict
    retrieval_markdown: str
    offline_markdown: str
    five_agents_markdown: str = ""

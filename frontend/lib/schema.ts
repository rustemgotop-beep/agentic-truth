// Generated from docs/openapi.json by npm run types.
export type Added = {
  added: number;
};

export type Body_pdf_import_api_v1_pdf_import_post = {
  file: File;
  first?: number;
  last?: number;
  selected_ids: Array<string>;
};

export type Body_pdf_preview_api_v1_pdf_preview_post = {
  file: File;
  first?: number;
  last?: number;
};

export type Calculation = {
  direction?: "both" | "left" | "right";
  domain: string;
  expected: string;
  expression: string;
};

export type Chat = {
  created_at: string;
  id: string;
  title: string;
  updated_at: string;
};

export type Chats = {
  items: Array<Chat>;
  total: number;
};

export type Conversation = {
  created_at: string;
  id: string;
  runs: Array<Run>;
  title: string;
  updated_at: string;
};

export type Edge = {
  from: string;
  relation: string;
  to: string;
};

export type Evidence = {
  edges: Array<Edge>;
  metadata: Record<string, unknown>;
  nodes: Array<Node>;
};

export type Finding = {
  correction: string;
  reason: string;
  severity: "critical" | "minor";
  step_id: string;
};

export type HTTPValidationError = {
  detail?: Array<ValidationError>;
};

export type Health = {
  lean_available: boolean;
  materials: number;
  model: string;
  model_configured: boolean;
  read_only: boolean;
  retrieval: string;
  status: string;
};

export type Lean = {
  code?: string | null;
  goal?: string | null;
  status: "proved" | "disproved" | "unsupported" | "unavailable" | "error";
};

export type Material = {
  category: string;
  content: string;
  dependencies?: Array<string>;
  id: string;
  latex_formula?: string;
  page?: number | null;
  part?: number | null;
  source: string;
  tags?: Array<string>;
  theorem: string;
};

export type Materials = {
  items: Array<Material>;
  total: number;
};

export type Metrics = {
  avg_latency_sec: number | null;
  model_calls: number;
  p95_sec: number | null;
  retrieval_fallbacks: number;
  revisions: number;
  statuses: Record<string, number>;
  token_runs: number;
  tokens: number | null;
  total: number;
  verdicts: Record<string, number>;
};

export type NewMaterial = {
  category: string;
  content: string;
  latex_formula?: string;
  source: string;
  tags?: Array<string>;
  theorem: string;
};

export type Node = {
  id: string;
  label: string;
  type: string;
};

export type Preview = {
  empty_pages: Array<number>;
  items: Array<Material>;
  page_count: number;
};

export type Proof = {
  assessment?: "ACCEPT" | "REJECT" | "INCONCLUSIVE";
  conclusion: string;
  counterexample?: string;
  steps: Array<ProofStep>;
  unresolved_goals: Array<string>;
};

export type ProofPlan = {
  claim: string;
  given_assumptions: Array<string>;
  missing_assumptions: Array<string>;
  required_lemmas: Array<string>;
  strategy: string;
  subgoals: Array<string>;
};

export type ProofStep = {
  assumptions_used: Array<string>;
  calculation?: Calculation | null;
  depends_on: Array<string>;
  goal: number;
  id: string;
  justification: string;
  source_ids: Array<string>;
  statement: string;
  verification_type: "symbolic" | "logical" | "theorem_application" | "definition";
};

export type Reports = {
  five_agents_markdown?: string;
  models: Record<string, unknown>;
  offline_markdown: string;
  retrieval_markdown: string;
};

export type Result = {
  assumptions?: Array<string>;
  checked_steps?: Array<string>;
  checks?: Array<VerificationResult>;
  clarification?: string;
  con_evidence?: string;
  conclusion_failure?: string;
  confidence_score?: number | null;
  counterexample?: string | null;
  counterexample_scope?: string;
  critique_unavailable?: boolean;
  decision_code?: string;
  decision_reason?: string;
  final_answer: string;
  findings?: Array<Finding>;
  history?: Array<Round>;
  issues?: Array<string>;
  iteration?: number;
  judge_feedback?: string;
  lean?: Lean | null;
  logical_gaps?: Array<string>;
  original_defect?: string;
  plan?: ProofPlan | null;
  premise_check?: string;
  pro_evidence?: string;
  proof?: Proof | null;
  proof_graph?: Evidence | null;
  proof_unavailable?: boolean;
  rejection_basis?: string;
  retrieved_chunks?: Array<Source>;
  review_retried?: boolean;
  review_verdict?: string;
  round_limit?: number | null;
  sympy_code?: string;
  sympy_result?: string;
  sympy_status?: string;
  task_type: string;
  verdict: "ACCEPT" | "REJECT" | "INCONCLUSIVE" | "REVISE";
  warnings?: Array<string>;
};

export type Round = {
  blockers?: Array<string>;
  checks: Array<VerificationResult>;
  decision_code?: string;
  decision_reason?: string;
  feedback: string;
  findings: Array<Finding>;
  iteration: number;
  plan: Record<string, unknown>;
  proof: Record<string, unknown>;
  repair_ids: Array<string>;
  round_limit?: number;
  route: string;
  source_ids: Array<string>;
  verdict: string;
  warnings?: Array<string>;
};

export type Run = {
  chat_id: string;
  created_at: string;
  error: string | null;
  finished_at: string | null;
  id: string;
  metrics: RunMetrics | null;
  query: string;
  result: Result | null;
  status: "queued" | "running" | "completed" | "failed" | "cancelled";
};

export type RunMetrics = {
  latency_sec: number;
  model_calls: number;
  retrieval: string;
  retrieval_fallback: boolean;
  tokens: number | null;
};

export type Source = {
  content: string;
  id: string;
  origin: string;
  source: string;
};

export type Start = {
  chat_id?: string | null;
  query: string;
};

export type Title = {
  title: string;
};

export type ValidationError = {
  ctx?: Record<string, unknown>;
  input?: unknown;
  loc: Array<string | number>;
  msg: string;
  type: string;
};

export type VerificationResult = {
  code?: string;
  details: string;
  failure_kind?: "technical" | "mismatch" | null;
  status: "matched" | "failed" | "review" | "skipped";
  step_id: string;
};

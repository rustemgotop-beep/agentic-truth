from typing import Literal
from pydantic import Field, field_validator
from core.contracts import Contract


class ProofPlan(Contract):
    """Сформулируй утверждение, условия, стратегию и подцели."""
    claim: str = Field(min_length=1)
    given_assumptions: list[str]
    missing_assumptions: list[str]
    strategy: str = Field(min_length=1)
    required_lemmas: list[str]
    subgoals: list[str] = Field(min_length=1, max_length=10)


class Calculation(Contract):
    expression: str = Field(min_length=1, max_length=512)
    expected: str = Field(min_length=1, max_length=512)
    domain: str = Field(min_length=1)
    direction: Literal["both", "left", "right"] = "both"


class DirectCalculation(Calculation):
    """Вычисли одно выражение SymPy и отдельно запиши ожидаемый результат и обоснование."""
    assessment: Literal["ACCEPT", "REJECT", "INCONCLUSIVE"] = "INCONCLUSIVE"
    justification: str = Field(min_length=1)


class ProofStep(Contract):
    id: str = Field(pattern=r"^s[1-9][0-9]?$")
    statement: str = Field(min_length=1)
    justification: str = Field(min_length=1)
    depends_on: list[str]
    assumptions_used: list[str]
    source_ids: list[str]
    goal: int = Field(ge=1)
    verification_type: Literal["symbolic", "logical", "theorem_application", "definition"]
    calculation: Calculation | None = None

    @field_validator("calculation", mode="before")
    @classmethod
    def empty_calculation(cls, value):
        # Некоторые ответы API заполняют необязательный объект строковыми заглушками.
        if isinstance(value, dict) and all(str(value.get(k)).lower() in {"none", "null", ""}
                                           for k in ("expression", "expected", "domain")):
            return None
        return value


class Proof(Contract):
    """Верни последовательность обоснованных шагов и вывод."""
    assessment: Literal["ACCEPT", "REJECT", "INCONCLUSIVE"] = "INCONCLUSIVE"
    steps: list[ProofStep] = Field(min_length=1, max_length=16)
    conclusion: str = Field(min_length=1)
    unresolved_goals: list[str]
    counterexample: str = ""


class VerificationResult(Contract):
    step_id: str
    status: Literal["matched", "failed", "review", "skipped"]
    details: str
    code: str = ""
    failure_kind: Literal["technical", "mismatch"] | None = None

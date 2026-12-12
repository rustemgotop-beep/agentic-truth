"""Проверка тезиса с явным разделением гипотез и вывода."""
from typing import Literal
from pydantic import Field

from core.contracts import Contract
from agents.prover.schemas import ProofPlan, Proof, ProofStep


class Argument(Contract):
    statement: str = Field(min_length=1)
    justification: str = Field(min_length=1)
    source_ids: list[str] = Field(default_factory=list)


class ClaimAnalysis(Contract):
    """Доказательство или контрпример. В arguments обоснуй все переходы и условия."""
    assessment: Literal["ACCEPT", "REJECT", "INCONCLUSIVE"]
    arguments: list[Argument] = Field(min_length=1, max_length=14)
    counterexample: str = ""
    contradiction: str = ""
    conclusion: str = Field(min_length=1)


CLAIM = """Определи истинность тезиса без предположения о правильном ответе.
Восстанови кванторы, множество и гипотезы. Проверь вырожденные случаи, границы,
разрывы, нули производных и знаменателей, необходимость компактности и полноты.
Для обратного отображения не подменяй строгую монотонность положительностью производной.
Для REJECT дай конкретный объект в counterexample. В arguments отдельно докажи
каждую исходную гипотезу для этого объекта. В contradiction вычисли или докажи нарушение
вывода. Пример без одной из гипотез не подходит. Для ACCEPT обязательно приведи общее
доказательство по шагам в arguments. Отсутствие найденного контрпримера недостаточно.
Если основания неполны, выбери INCONCLUSIVE. В conclusion сформулируй итог.
Ссылки source_ids указывай только на использованные ID из материалов, иначе []."""


def claim_plan(query):
    return ProofPlan(claim=query, given_assumptions=[], missing_assumptions=[],
                     strategy="Проверка гипотез и следствия в исходной области",
                     required_lemmas=[], subgoals=["Доказать тезис или построить контрпример"])


def claim_proof(result):
    issues = []
    steps = []
    def append(statement, reason, refs):
        steps.append(ProofStep(id=f"s{len(steps)+1}", goal=1, statement=statement,
                               justification=reason, verification_type="logical",
                               depends_on=[s.id for s in steps], assumptions_used=[], source_ids=refs))
    if result.assessment == "REJECT":
        if not result.counterexample or not result.contradiction:
            issues.append("Не обоснован контрпример к исходному тезису")
        if result.counterexample:
            append("Рассмотрим объект", result.counterexample, [])
    elif result.assessment == "INCONCLUSIVE":
        issues.append("Не удалось установить истинность тезиса")
    elif result.counterexample or result.contradiction:
        issues.append("Принятие тезиса противоречит заявленному опровержению")
    for arg in result.arguments:
        append(arg.statement, arg.justification, arg.source_ids)
    if result.assessment == "REJECT" and result.contradiction:
        append("Проверка нарушения вывода", result.contradiction, [])
    return Proof(steps=steps, conclusion=result.conclusion, unresolved_goals=issues,
                 assessment=result.assessment, counterexample=result.counterexample)

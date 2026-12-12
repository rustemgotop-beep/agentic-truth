"""Разбор присланной цепочки рассуждений без подмены её доказательством тезиса."""
from typing import Literal
from pydantic import Field

from core.contracts import Contract
from agents.prover.schemas import ProofPlan, Proof, ProofStep


class Transition(Contract):
    fragment: str = Field(min_length=1)
    reasoning: str = Field(min_length=1)
    status: Literal["valid", "invalid", "uncertain"]
    source_ids: list[str] = Field(default_factory=list)


class Submission(Contract):
    """Проверяй переходы в порядке автора до первого дефекта включительно."""
    transitions: list[Transition] = Field(min_length=1, max_length=16)
    conclusion: str = Field(min_length=1)
    complete: bool


INSTRUCTION = """Разбери доказательство из query, сохраняя исходную задачу и направление импликаций.
В transitions укажи для каждого логического перехода fragment (короткая дословная цитата из
query без изменения символов), reasoning (самостоятельное обоснование оценки), status
(valid, invalid или uncertain). Проверь необходимые и достаточные условия, область,
кванторы, знаки и деление на ноль. Остановись на первом доказанном дефекте. Укажи,
какое условие нарушено или почему переход неверен. Верный итог не оправдывает ошибку.
Если дефекта нет, проверь все переходы и достижение вывода. complete=true только при
полной проверке или при обнаружении первого доказанного дефекта. Не достраивай
отсутствующее доказательство. source_ids содержит ID только действительно применённых
материалов, иначе []. В conclusion кратко объясни итог для пользователя."""


def submission_plan(query):
    return ProofPlan(claim=query, given_assumptions=[], missing_assumptions=[],
                     strategy="Последовательная проверка рассуждения пользователя", required_lemmas=[],
                     subgoals=["Проверить переходы и обосновать оценку решения"])


def to_proof(query, analysis):
    steps = []
    assessment = "ACCEPT" if analysis.complete else "INCONCLUSIVE"
    for index, item in enumerate(analysis.transitions, 1):
        if " ".join(item.fragment.split()) not in " ".join(query.split()):
            raise ValueError("Отсутствует указанный фрагмент исходного доказательства")
        label = {"valid": "Обосновано", "invalid": "Ошибка", "uncertain": "Требует проверки"}[item.status]
        steps.append(ProofStep(id=f"s{index}", statement=f"{label} — «{item.fragment}»",
                               justification=item.reasoning, goal=1, verification_type="logical",
                               depends_on=[f"s{index-1}"] if index > 1 else [],
                               assumptions_used=[], source_ids=item.source_ids))
        if item.status == "invalid":
            assessment = "REJECT"
            break
        if item.status == "uncertain":
            assessment = "INCONCLUSIVE"
    unresolved = ["Разбор не завершён"] if assessment == "INCONCLUSIVE" else []
    return Proof(steps=steps, conclusion=analysis.conclusion, unresolved_goals=unresolved, assessment=assessment)

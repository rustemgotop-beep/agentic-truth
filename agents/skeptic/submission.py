"""Два объекта рецензирования — работа пользователя и её разбор."""
from typing import Literal
from pydantic import Field

from core.contracts import Contract, Finding, Review


class AnalysisCheck(Contract):
    step_id: str = Field(min_length=1)
    agrees_with_analysis: bool
    reason: str = Field(min_length=1)


class SubmissionReview(Contract):
    """Отдельно оцени работу пользователя и обоснованность каждого комментария."""
    submission_verdict: Literal["ACCEPT", "REJECT", "INCONCLUSIVE"]
    original_defect: str = ""
    independent_reasoning: str = Field(min_length=1)
    analysis_checks: list[AnalysisCheck] = Field(min_length=1, max_length=16)


PROMPT = """Ты проверяешь две работы. Сначала исследуй только присланное рассуждение
в query и запиши собственную проверку в independent_reasoning. В submission_verdict укажи
ACCEPT при верном доказательстве, REJECT при ошибке пользователя, INCONCLUSIVE при
нехватке информации. Для REJECT обязательно запиши первый неверный переход и причину
в original_defect. Для ACCEPT оставь original_defect пустым.
Затем оцени комментарии рецензента из proof. Для каждого шага укажи step_id и обоснование
в reason. agrees_with_analysis=true означает, что комментарий рецензента математически
правилен. Например, если пользователь неверно применил теорему, а рецензент верно объяснил
почему, submission_verdict=REJECT и agrees_with_analysis=true. Если рецензент пропустил
ошибку, придумал условие или ошибся сам, укажи false и объясни возражение."""


def as_review(result):
    if result.submission_verdict == "ACCEPT" and result.original_defect:
        raise ValueError("Нельзя принять работу с обнаруженной ошибкой")
    return Review(assessment=result.submission_verdict, original_defect=result.original_defect,
                  summary=result.independent_reasoning,
                  checked_steps=[item.step_id for item in result.analysis_checks],
                  findings=[Finding(step_id=item.step_id, severity="critical", reason=item.reason,
                                    correction="Перепроверить комментарий к переходу")
                            for item in result.analysis_checks if not item.agrees_with_analysis])

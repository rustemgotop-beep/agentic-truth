"""Полностью заданные пределы одночлена в целой точке."""
import re


def power_limit(query):
    text = query.strip().strip("$").strip()
    match = re.fullmatch(
        r"(?:[Вв]ычисли\s+)?\\lim_\{\s*x\s*(?:\\to|→)\s*(-?\d{1,2})\s*\}\s*x\^(?:\{([1-9]\d?)\}|([1-9]))", text)
    if not match:
        return None
    point, power = int(match[1]), int(match[2] or match[3])
    return (point, power) if abs(point**power) <= 10**9 else None


def calculation_query(query):
    """Отделяем просьбу о пояснении, сохраняя дополнительные математические требования."""
    return re.sub(
        r"\s+и\s+(?:объясни|поясни|распиши|покажи)\s+(?:каждый шаг|решение|все шаги|пошагово)[.!?]?\s*$",
        "", query.strip(), flags=re.I)


def sine_limit(query):
    """Только двусторонний предел sin(kx)/x при x → 0, без дополнительных слагаемых."""
    text = re.sub(r"^(?:вычисли|найди|посчитай)\s+(?:предел\s+)?", "",
                  calculation_query(query), flags=re.I).rstrip(".!?").strip()
    if text.startswith("$") and text.endswith("$"):
        text = text[1:-1].strip()
    match = re.fullmatch(
        r"\\lim_\{\s*x\s*(?:\\to|→)\s*0\s*\}\s*\\frac\{\s*\\sin\s*"
        r"(?P<open>\()?\s*(?P<k>-?[1-9][0-9]?)\s*x\s*(?(open)\))\s*\}\s*\{\s*x\s*\}", text)
    return int(match["k"]) if match else None


def sine_proof(k):
    from agents.prover.schemas import Calculation, Proof, ProofStep

    def step(index, statement, justification, kind, calculation=None):
        return ProofStep(id=f"s{index}", statement=statement, justification=justification, goal=1,
                         depends_on=[f"s{index-1}"] if index > 1 else [], verification_type=kind,
                         assumptions_used=[], source_ids=[], calculation=calculation)

    return Proof(steps=[
        step(1, rf"Положим $u={k}x$. При $x\to 0$ имеем $u\to 0$.",
             "Замена линейна с ненулевым коэффициентом и сохраняет двусторонний переход к нулю.", "logical"),
        step(2, rf"$\frac{{\sin({k}x)}}{{x}}={k}\cdot\frac{{\sin u}}{{u}}$.",
             r"В проколотой окрестности нуля $x\ne 0$, поэтому деление допустимо.", "logical"),
        step(3, r"$\lim_{u\to 0}\frac{\sin u}{u}=1$.",
             "Применяем первый замечательный предел для аргумента в радианах.", "theorem_application"),
        step(4, rf"$\lim_{{x\to 0}}\frac{{\sin({k}x)}}{{x}}={k}\cdot 1={k}$.",
             "Выносим постоянный множитель за знак предела.", "symbolic",
             Calculation(expression=f"sp.limit(sp.sin({k}*x)/x,x,0)", expected=str(k),
                         direction="both", domain="R, x ≠ 0")),
    ], conclusion=str(k), unresolved_goals=[], assessment="ACCEPT")

"""Делимость произведения целых линейных множителей. Только полное совпадение."""
import re
from math import prod

from agents.prover.schemas import Proof, ProofPlan, ProofStep


def residue_proof(query):
    match = re.fullmatch(
        r"(?:[Дд]окаж(?:и|ите),? что )?для (?:любого|каждого) целого (?:числа )?n "
        r"(?:произведение )?(n(?: *(?:[⋅·*] *)?\( *n *[+−-] *[0-9]{1,3} *\)){1,8}) "
        r"делится на ([1-9][0-9]?)[.!?]?", " ".join(query.split()))
    if not match or not 2 <= int(match[2]) <= 24:
        return None
    d = int(match[2])
    expression = match[1].replace("−", "-").replace(" ", "").replace("*", "·")
    offsets = [0] + [int(x) for x in re.findall(r"[+-][0-9]+", expression)]
    values = [prod(r + a for a in offsets) for r in range(d)]
    bad = next((r for r, v in enumerate(values) if v % d), None)
    plan = ProofPlan(claim=query, given_assumptions=["n ∈ ℤ"], missing_assumptions=[],
                     strategy="Проверка всех классов вычетов", required_lemmas=[],
                     subgoals=["Проверить делимость или предъявить контрпример"])
    def step(i, statement, reason):
        return ProofStep(id=f"s{i}", goal=1, statement=statement, justification=reason,
                         depends_on=["s1"] if i == 2 else [], verification_type="logical",
                         assumptions_used=["n ∈ ℤ"], source_ids=[])

    if bad is not None:
        example = f"$n={bad}$"
        steps = [step(1, f"Возьмём {example}.", "Это целое число."),
                 step(2, f"$P({bad})={values[bad]}$ при $P(n)={expression}$.",
                      f"Остаток от деления этого значения на {d} равен {values[bad] % d}.")]
        conclusion = "Утверждение неверно."
    else:
        example = ""
        table = ", ".join(f"P({r})={v}" for r, v in enumerate(values))
        steps = [step(1, rf"Пусть $P(n)={expression}$ и $n\equiv r\pmod{{{d}}}$, где $0\le r<{d}$.",
                      rf"У каждого целого числа есть такой остаток. Каждый множитель при замене "
                      rf"$n$ на $r$ меняется на кратное {d}, поэтому $P(n)\equiv P(r)\pmod{{{d}}}$."),
                 step(2, f"Подстановка всех остатков даёт ${table}$.",
                      f"Все полученные значения кратны {d}. Перебраны все классы, в том числе для отрицательных n.")]
        conclusion = f"Для каждого целого $n$ произведение ${expression}$ делится на {d}."
    return plan, Proof(steps=steps, conclusion=conclusion, counterexample=example,
                       assessment="ACCEPT" if bad is None else "REJECT", unresolved_goals=[])

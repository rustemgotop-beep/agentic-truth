import json

PLAN = json.dumps(dict(claim="Тезис", given_assumptions=[], missing_assumptions=[],
                       strategy="Прямое доказательство", required_lemmas=[], subgoals=["Цель"]))


def draft(calculation=None):
    step = dict(id="s1", statement="Черновик", justification="Аргумент", depends_on=[],
                assumptions_used=[], source_ids=[] if calculation else ["rolle_theorem"], goal=1,
                verification_type="symbolic" if calculation else "logical", calculation=calculation)
    return json.dumps(dict(steps=[step], conclusion="Вывод", unresolved_goals=[]))

"""Единая идентификация темы для локальных примеров и каталога."""
def topic(query):
    q = query.lower()
    if "больцано" in q and "вейерштрасс" in q:
        return "bolzano_weierstrass"
    if "множител" in q or "условн" in q and "экстрем" in q:
        return "lagrange_multipliers"
    if "тейлор" in q:
        return "taylor_formula"
    if "без дифференцируемости" in q or "без непрерывности" in q:
        return ""
    for key, ident in [("ролл", "rolle_theorem"), ("больцано", "bolzano_cauchy"),
                       ("лагранж", "lagrange_theorem"), ("первый замечательный предел", "first_remarkable_limit"),
                       ("sin(x)/x", "first_remarkable_limit"), ("ньютон", "newton_leibniz"),
                       ("грин", "green_formula"), ("вейерштрасс", "weierstrass_extreme"),
                       ("шварц", "schwarz_mixed_derivatives")]:
        if key in q:
            return ident
    return ""

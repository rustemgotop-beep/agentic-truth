import unittest
import tests  # Настраивает автономный режим при discovery без -t .
from rag.qdrant_store import qdrant_store as store


CASES = [
    ("rolle_theorem", "Теорема Ролля о нуле производной"),
    ("lagrange_theorem", "Теорема о конечном приращении"),
    ("green_formula", "Циркуляция по границе плоской области и двойной интеграл"),
    ("newton_leibniz", "Вычисление интеграла через первообразную"),
    ("bolzano_cauchy", "Корень непрерывной функции при смене знака"),
    ("first_remarkable_limit", "Предел синуса делённого на аргумент при нуле"),
    ("squeeze", "Предел функции между двумя функциями с одинаковым пределом"),
    ("nested_intervals", "Принцип вложенных отрезков"),
    ("continuous_nondifferentiable", "Каждая непрерывная функция дифференцируема"),
    ("harmonic_divergence", "Если общий член стремится к нулю, то ряд сходится"),
    ("uniform_limit", "Непрерывность равномерного предела"),
    ("geometric_series", "Сумма бесконечной геометрической прогрессии"),
]


def ranks():
    for expected, query in CASES:
        ids = [item["id"] for item in store.search(query, top_k=3)]
        yield expected, ids.index(expected) + 1 if expected in ids else 0


class TestRetrieval(unittest.TestCase):
    def test_reference_material_in_top_three(self):
        for expected, rank in ranks():
            with self.subTest(expected=expected):
                self.assertGreater(rank, 0)


if __name__ == "__main__":
    results = dict(ranks())
    print(results)
    print("Hit@1", list(results.values()).count(1), "Hit@3", sum(map(bool, results.values())), "/", len(results))

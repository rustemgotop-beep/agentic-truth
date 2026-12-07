"""
Бенчмарк-датасет для автоматизированного тестирования мультиагентной системы (Евгений Рудко).
Охватывает различные типы задач:
- Классические теоремы анализа 1D
- Замечательные пределы
- Интегральное исчисление
- Векторный анализ 2D
- Тест на выявление ошибок / фальсификацию
"""
from typing import List, Dict, Any

BENCHMARK_CASES: List[Dict[str, Any]] = [
    {
        "id": "CASE_01_BOLZANO",
        "expected_source": "bolzano_cauchy",
        "category": "Непрерывность",
        "query": "Докажи теорему Больцано-Коши об обращении непрерывной функции в ноль",
        "expected_verdict": "ACCEPT",
        "expected_tool": "solve"
    },
    {
        "id": "CASE_02_ROLLE",
        "expected_source": "rolle_theorem",
        "category": "Дифференцируемость",
        "query": "Сформулируй и строго докажи теорему Ролля о нуле производной",
        "expected_verdict": "ACCEPT",
        "expected_tool": "diff"
    },
    {
        "id": "CASE_03_LAGRANGE",
        "expected_source": "lagrange_theorem",
        "category": "Теоремы о среднем",
        "query": "Докажи теорему Лагранжа о конечном приращении",
        "expected_verdict": "ACCEPT",
        "expected_tool": "diff"
    },
    {
        "id": "CASE_04_LIMIT",
        "expected_source": "first_remarkable_limit",
        "category": "Пределы",
        "query": "Докажи Первый замечательный предел для sin(x)/x при x стремящемся к 0",
        "expected_verdict": "ACCEPT",
        "expected_tool": "limit"
    },
    {
        "id": "CASE_05_INTEGRAL",
        "expected_source": "newton_leibniz",
        "category": "Интегралы",
        "query": "Докажи формулу Ньютона-Лейбница для определенного интеграла",
        "expected_verdict": "ACCEPT",
        "expected_tool": "integrate"
    },
    {
        "id": "CASE_06_GREEN",
        "expected_source": "green_formula",
        "category": "Векторный анализ",
        "query": "Докажи формулу Грина, связывающую криволинейный интеграл с двойным интегралом",
        "expected_verdict": "ACCEPT",
        "expected_tool": "integrate"
    },
    {
        "id": "FALSE_CONTINUITY",
        "category": "Контрпример",
        "query": "Докажи, что каждая непрерывная функция дифференцируема",
        "expected_verdict": "REJECT",
        "expected_source": "continuous_nondifferentiable",
    },
    {
        "id": "FALSE_SERIES",
        "category": "Контрпример",
        "query": "Верно ли, что ряд сходится, если его общий член стремится к нулю?",
        "expected_verdict": "REJECT",
        "expected_source": "harmonic_divergence",
    },
    {
        "id": "MISSING_CONTEXT",
        "category": "Недостаточно данных",
        "query": "Верно ли последнее равенство из моего решения?",
        "expected_verdict": "INCONCLUSIVE",
    },
]

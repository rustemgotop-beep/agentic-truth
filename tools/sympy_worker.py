"""Один запрос на процесс. Интерпретируем только небольшой набор математических операций."""
import ast
import json
import operator
import sys


class SecurityError(ValueError):
    pass


BINARY = {ast.Add: operator.add, ast.Sub: operator.sub, ast.Mult: operator.mul,
          ast.Div: operator.truediv, ast.Pow: operator.pow}
FUNCTIONS = set("sin cos tan exp log sqrt limit diff integrate solve series simplify summation Abs factorial expand factor Rational Eq".split())
SYMBOLS = set("xyztabcnk")


def reject():
    raise SecurityError("Недопустимая операция в математическом выражении")


def name(node):
    if isinstance(node, ast.Name):
        return node.id
    if isinstance(node, ast.Attribute) and isinstance(node.value, ast.Name) and node.value.id == "sp":
        return node.attr
    reject()


class SymPyASTValidator(ast.NodeVisitor):
    def generic_visit(self, node):
        if not isinstance(node, (ast.Module, ast.Expr, ast.Load, ast.Tuple, ast.List,
                                 ast.UnaryOp, ast.UAdd, ast.USub, ast.BinOp, *BINARY, ast.Eq)):
            reject()
        super().generic_visit(node)

    def visit_Constant(self, node):
        if type(node.value) not in (int, float) or abs(node.value) > 10**9:
            reject()

    def visit_Name(self, node):
        key = name(node)
        if key.startswith("_"):
            reject()
        if key not in SYMBOLS | {"pi", "oo", "E"}:
            raise NameError("Неизвестный символ " + key)

    visit_Attribute = visit_Name

    def visit_Call(self, node):
        if name(node.func) not in FUNCTIONS or node.keywords:
            reject()
        for arg in node.args:
            self.visit(arg)

    def visit_Compare(self, node):
        if len(node.ops) != 1 or not isinstance(node.ops[0], ast.Eq):
            reject()
        self.visit(node.left)
        self.visit(node.comparators[0])


def parse(code):
    if not code:
        raise ValueError("Пустое выражение")
    if len(code) > 2048:
        reject()
    tree = ast.parse(code)
    if len(list(ast.walk(tree))) > 180:
        reject()
    SymPyASTValidator().visit(tree)
    if len(tree.body) != 1:
        reject()
    return tree.body[0].value


def calculate(tree, expected=None, direction="both"):
    import sympy as sp
    symbols = {k: sp.Symbol(k, integer=True, positive=True) if k in "nk"
               else sp.Symbol(k, real=True) for k in SYMBOLS}
    symbols.update(pi=sp.pi, oo=sp.oo, E=sp.E)

    def read(node):
        if isinstance(node, ast.Constant):
            return sp.Rational(str(node.value))
        if isinstance(node, (ast.Tuple, ast.List)):
            return sp.Tuple(*(read(x) for x in node.elts))
        if isinstance(node, ast.UnaryOp):
            value = read(node.operand)
            return -value if isinstance(node.op, ast.USub) else value
        if isinstance(node, ast.BinOp):
            a, b = read(node.left), read(node.right)
            if not isinstance(a, sp.Expr) or not isinstance(b, sp.Expr):
                reject()
            if isinstance(node.op, ast.Pow) and b.is_number and abs(b) > 10000:
                reject()
            return BINARY[type(node.op)](a, b)
        if isinstance(node, ast.Compare):
            return sp.Eq(read(node.left), read(node.comparators[0]))
        if isinstance(node, ast.Call):
            fn = name(node.func)
            args = [read(x) for x in node.args]
            if fn == "limit":
                if len(args) != 3:
                    reject()
                if direction == "both" and args[2] not in (sp.oo, -sp.oo):
                    left, right = (sp.limit(*args, dir=d) for d in ("-", "+"))
                    if left != right:
                        raise ValueError("Односторонние пределы различаются")
                    return left
                return sp.limit(*args, dir="-" if direction == "left" else "+")
            return getattr(sp, fn)(*args)
        return symbols[name(node)]

    result = read(tree)
    if result is sp.false or result is False:
        raise ValueError("Сравнение вернуло False")
    if isinstance(result, sp.Equality) or result in (sp.nan, sp.zoo):
        raise ValueError("Результат не определён или равенство не установлено")
    if isinstance(result, sp.Basic) and result.has(sp.Integral, sp.Limit, sp.Derivative, sp.Sum):
        raise ValueError("Вычисление осталось незавершённым")
    if expected is not None:
        target = read(parse(expected))
        if isinstance(result, list):
            if not isinstance(target, sp.Tuple) or set(result) != set(target):
                raise ValueError("Наборы решений различаются")
        elif result != target and sp.simplify(result - target) != 0:
            raise ValueError(f"Вычислено {result}, ожидалось {target}")
    text = str(result)
    if len(text) > 8192:
        raise ValueError("Слишком большой результат")
    return text


if __name__ == "__main__":
    try:
        if sys.platform != "win32":
            import resource
            resource.setrlimit(resource.RLIMIT_CPU, (4, 5))
            if sys.platform.startswith("linux"):
                resource.setrlimit(resource.RLIMIT_AS, (512 * 1024**2,) * 2)
        code, expected, direction = json.load(sys.stdin)
        response = [True, calculate(parse(code), expected, direction)]
    except Exception as exc:
        response = [False, f"{type(exc).__name__}: {str(exc)[:250]}"]
    print(json.dumps(response))

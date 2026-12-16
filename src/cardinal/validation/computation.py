"""A restricted evaluator for numeric cards' `computation` expressions.

The expression is parsed with `ast` and checked against an allowlist before
anything runs: numbers, arithmetic, a few math functions and constants, and
`scipy.stats` distribution methods such as `norm.cdf(1.5)` or
`binom.pmf(3, 10, 0.4)`. Anything else is refused and nothing is evaluated.
"""

from __future__ import annotations

import ast
import math
from typing import Any, Callable

MAX_NODES = 200
MAX_EXPONENT = 1000
MAX_COMBINATORIAL = 5000

CONSTANTS = {"pi": math.pi, "e": math.e, "inf": math.inf}

FUNCTIONS: dict[str, Callable[..., float]] = {
    "sqrt": math.sqrt, "exp": math.exp, "log": math.log, "log10": math.log10,
    "log2": math.log2, "abs": abs, "sin": math.sin, "cos": math.cos, "tan": math.tan,
    "asin": math.asin, "acos": math.acos, "atan": math.atan, "sinh": math.sinh,
    "cosh": math.cosh, "tanh": math.tanh, "factorial": math.factorial, "comb": math.comb,
    "perm": math.perm, "gamma": math.gamma, "lgamma": math.lgamma, "erf": math.erf,
    "erfc": math.erfc, "min": min, "max": max, "sum": lambda *a: sum(a),
    "round": round,
}

DISTRIBUTIONS = {
    "norm", "t", "chi2", "f", "gamma", "beta", "expon", "uniform", "lognorm",
    "binom", "poisson", "geom", "nbinom", "hypergeom",
}
DISTRIBUTION_METHODS = {
    "pdf", "pmf", "cdf", "sf", "ppf", "isf", "mean", "var", "std",
}

_BINOPS = {
    ast.Add: lambda a, b: a + b, ast.Sub: lambda a, b: a - b,
    ast.Mult: lambda a, b: a * b, ast.Div: lambda a, b: a / b,
    ast.Pow: lambda a, b: a ** b, ast.FloorDiv: lambda a, b: a // b,
    ast.Mod: lambda a, b: a % b,
}
_UNARYOPS = {ast.UAdd: lambda a: +a, ast.USub: lambda a: -a}


class ComputationError(Exception):
    """The expression cannot be evaluated.

    `disallowed` is True when it uses something outside the allowed set, in
    which case nothing was run.
    """

    def __init__(self, message: str, disallowed: bool = False):
        super().__init__(message)
        self.disallowed = disallowed


def _name_of_call(node: ast.Call) -> str:
    f = node.func
    if isinstance(f, ast.Name):
        return f.id
    if isinstance(f, ast.Attribute):
        parts = []
        cur: ast.AST = f
        while isinstance(cur, ast.Attribute):
            parts.append(cur.attr)
            cur = cur.value
        if isinstance(cur, ast.Name):
            parts.append(cur.id)
        else:
            parts.append("<expression>")
        return ".".join(reversed(parts))
    return "<expression>"


def check(tree: ast.AST) -> None:
    """Raise ComputationError(disallowed=True) unless every node is allowed."""
    nodes = list(ast.walk(tree))
    if len(nodes) > MAX_NODES:
        raise ComputationError("expression is too large", disallowed=True)
    for node in nodes:
        if isinstance(node, (ast.Expression, ast.Load, ast.operator, ast.unaryop, ast.keyword)):
            continue
        if isinstance(node, ast.Constant):
            if isinstance(node.value, bool) or not isinstance(node.value, (int, float)):
                raise ComputationError(f"constant {node.value!r} is not a number", disallowed=True)
            continue
        if isinstance(node, ast.BinOp):
            if type(node.op) not in _BINOPS:
                raise ComputationError("operator is not allowed", disallowed=True)
            continue
        if isinstance(node, ast.UnaryOp):
            if type(node.op) not in _UNARYOPS:
                raise ComputationError("operator is not allowed", disallowed=True)
            continue
        if isinstance(node, ast.Name):
            continue  # resolved against the allowlists below
        if isinstance(node, ast.Attribute):
            continue  # only legal as the callee of an allowed call, checked below
        if isinstance(node, ast.Call):
            f = node.func
            if isinstance(f, ast.Name):
                if f.id not in FUNCTIONS:
                    raise ComputationError(f"function `{f.id}` is not allowed", disallowed=True)
            elif (isinstance(f, ast.Attribute) and isinstance(f.value, ast.Name)
                  and f.value.id in DISTRIBUTIONS and f.attr in DISTRIBUTION_METHODS):
                pass
            else:
                raise ComputationError(f"call to `{_name_of_call(node)}` is not allowed", disallowed=True)
            for a in node.args:
                if isinstance(a, ast.Starred):
                    raise ComputationError("starred arguments are not allowed", disallowed=True)
            continue
        raise ComputationError(f"`{type(node).__name__}` expressions are not allowed", disallowed=True)
    # Names must be constants, allowed functions (as callees) or distributions (as callees' owners).
    callee_ids: set[int] = set()
    for node in nodes:
        if isinstance(node, ast.Call):
            callee_ids.add(id(node.func))
            if isinstance(node.func, ast.Attribute):
                callee_ids.add(id(node.func.value))
    for node in nodes:
        if isinstance(node, ast.Name) and id(node) not in callee_ids and node.id not in CONSTANTS:
            raise ComputationError(f"name `{node.id}` is not allowed", disallowed=True)
        if isinstance(node, ast.Attribute) and id(node) not in callee_ids:
            raise ComputationError("attribute access is not allowed", disallowed=True)


def _eval(node: ast.AST, stats: Any) -> Any:
    if isinstance(node, ast.Expression):
        return _eval(node.body, stats)
    if isinstance(node, ast.Constant):
        return node.value
    if isinstance(node, ast.Name):
        return CONSTANTS[node.id]
    if isinstance(node, ast.UnaryOp):
        return _UNARYOPS[type(node.op)](_eval(node.operand, stats))
    if isinstance(node, ast.BinOp):
        a, b = _eval(node.left, stats), _eval(node.right, stats)
        if isinstance(node.op, ast.Pow) and abs(b) > MAX_EXPONENT:
            raise ComputationError("exponent is too large")
        return _BINOPS[type(node.op)](a, b)
    if isinstance(node, ast.Call):
        args = [_eval(a, stats) for a in node.args]
        kwargs = {k.arg: _eval(k.value, stats) for k in node.keywords if k.arg}
        f = node.func
        if isinstance(f, ast.Name):
            if f.id in ("factorial", "comb", "perm") and any(
                isinstance(a, (int, float)) and abs(a) > MAX_COMBINATORIAL for a in args
            ):
                raise ComputationError(f"argument to `{f.id}` is too large")
            return FUNCTIONS[f.id](*args, **kwargs)
        dist = getattr(stats, f.value.id)
        return getattr(dist, f.attr)(*args, **kwargs)
    raise ComputationError("unsupported expression")  # unreachable after check()


def evaluate(expression: str) -> float:
    """Evaluate a computation, or raise ComputationError."""
    try:
        tree = ast.parse(expression.strip(), mode="eval")
    except SyntaxError as exc:
        raise ComputationError(f"is not a valid expression ({exc.msg})") from exc
    check(tree)  # nothing runs unless every node is allowed
    from scipy import stats  # imported late: only needed when a card computes

    try:
        value = _eval(tree, stats)
        value = float(value)
    except ComputationError:
        raise
    except Exception as exc:  # math domain errors, bad argument counts, ...
        raise ComputationError(f"could not be evaluated ({type(exc).__name__}: {exc})") from exc
    if math.isnan(value) or math.isinf(value):
        raise ComputationError(f"evaluates to {value}")
    return value


def within_tolerance(stored: float, computed: float, tolerance: dict[str, Any]) -> bool:
    tol = float(tolerance.get("value", 0))
    if tolerance.get("kind") == "relative":
        return abs(computed - stored) <= tol * abs(stored)
    return abs(computed - stored) <= tol

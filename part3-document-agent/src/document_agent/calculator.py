"""Evaluate a small, bounded arithmetic grammar using Decimal and a restricted AST."""

import ast
import operator
import re
from decimal import Decimal, DecimalException, localcontext


class CalculatorError(ValueError):
    """The expression was invalid, unsafe, or outside the calculator's limits."""


_OPERATORS = {ast.Add: operator.add, ast.Sub: operator.sub, ast.Mult: operator.mul, ast.Div: operator.truediv}
_ALLOWED = re.compile(r"[0-9. ()+\-*/]{1,120}")
_MAGNITUDE = Decimal("1e12")
_MAX_DEPTH = 12


def calculate(expression: str) -> str:
    """Return a printable decimal for basic arithmetic, enforcing limits at every node."""
    expression = expression.strip()
    if not _ALLOWED.fullmatch(expression):
        raise CalculatorError("Use basic arithmetic with numbers and parentheses.")
    depth = 0
    for char in expression:
        if char == "(":
            depth += 1
            if depth > _MAX_DEPTH:
                raise CalculatorError("The expression has too many nested parentheses.")
        elif char == ")":
            depth -= 1

    def evaluate(node: ast.AST, level: int = 0) -> Decimal:
        if level > _MAX_DEPTH:
            raise CalculatorError("The expression is too complex.")
        if isinstance(node, ast.Constant) and type(node.value) in {int, float}:
            value = Decimal(ast.get_source_segment(expression, node) or "")
        elif isinstance(node, ast.UnaryOp) and type(node.op) in {ast.UAdd, ast.USub}:
            operand = evaluate(node.operand, level + 1)
            value = operand if isinstance(node.op, ast.UAdd) else -operand
        elif isinstance(node, ast.BinOp) and type(node.op) in _OPERATORS:
            left = evaluate(node.left, level + 1)
            right = evaluate(node.right, level + 1)
            if isinstance(node.op, ast.Div) and not right:
                raise CalculatorError("Division by zero is undefined.")
            value = _OPERATORS[type(node.op)](left, right)
        else:
            raise CalculatorError("Only basic arithmetic operators are allowed.")
        if not value.is_finite() or abs(value) > _MAGNITUDE or (value and abs(value) < Decimal("1e-18")):
            raise CalculatorError("The expression exceeds the supported numeric range.")
        return value

    try:
        tree = ast.parse(expression, mode="eval")
        with localcontext() as context:
            context.prec = 18
            value = evaluate(tree.body)
    except (SyntaxError, DecimalException, RecursionError):
        raise CalculatorError("The arithmetic expression is invalid.") from None
    return format(value.normalize(), "f") if value else "0"

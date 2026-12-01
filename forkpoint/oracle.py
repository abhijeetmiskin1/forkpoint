"""Replay supported transition source directly, without using the compiled model."""

import ast
from dataclasses import dataclass
from itertools import islice

from .semantics import MAX_FUNCTION_NODES, Scalar


@dataclass(frozen=True)
class OracleResult:
    status: str
    method: str = "restricted_python_source_replay"
    trace: tuple[Scalar, ...] = ()


class Unmodeled(Exception):
    pass


UNRETURNED = object()


def _value(node, bindings):
    if isinstance(node, ast.Name) and node.id in bindings:
        return bindings[node.id]
    if isinstance(node, ast.Constant) and type(node.value) in (bool, int, str, type(None)):
        return node.value
    if isinstance(node, ast.UnaryOp):
        value = _value(node.operand, bindings)
        if isinstance(node.op, ast.Not):
            return not value
        if type(value) is int and isinstance(node.op, (ast.USub, ast.UAdd)):
            return -value if isinstance(node.op, ast.USub) else +value
    if isinstance(node, ast.BoolOp):
        operands = (_value(value, bindings) for value in node.values)
        if isinstance(node.op, ast.And):
            return all(operands)
        if isinstance(node.op, ast.Or):
            return any(operands)
    if isinstance(node, ast.Compare) and len(node.ops) == 1 and len(node.comparators) == 1:
        left = _value(node.left, bindings)
        right = _value(node.comparators[0], bindings)
        operation = node.ops[0]
        if isinstance(operation, ast.Eq):
            return left == right
        if isinstance(operation, ast.NotEq):
            return left != right
        if type(left) is int and type(right) is int:
            if isinstance(operation, ast.Lt):
                return left < right
            if isinstance(operation, ast.LtE):
                return left <= right
            if isinstance(operation, ast.Gt):
                return left > right
            if isinstance(operation, ast.GtE):
                return left >= right
    raise Unmodeled


def _execute(body, bindings):
    for statement in body:
        if isinstance(statement, ast.Return):
            return None if statement.value is None else _value(statement.value, bindings)
        if not isinstance(statement, ast.If):
            raise Unmodeled
        branch = statement.body if _value(statement.test, bindings) else statement.orelse
        outcome = _execute(branch, bindings)
        if outcome is not UNRETURNED:
            return outcome
    return UNRETURNED


def validate(function: ast.FunctionDef, initial: Scalar, events: tuple[Scalar, ...]) -> OracleResult:
    names = [arg.arg for arg in function.args.posonlyargs + function.args.args]
    if (len(names) != 2 or len(events) > 8 or
            len(list(islice(ast.walk(function), MAX_FUNCTION_NODES + 1))) > MAX_FUNCTION_NODES):
        return OracleResult("unknown")
    body = function.body
    if body and (isinstance(body[0], ast.Expr) and isinstance(body[0].value, ast.Constant)
                 and isinstance(body[0].value.value, str)):
        body = body[1:]
    current = initial
    trace = []
    try:
        for event in events:
            current = _execute(body, {names[0]: current, names[1]: event})
            if current is UNRETURNED:
                return OracleResult("unknown")
            trace.append(current)
    except (Unmodeled, RecursionError):
        return OracleResult("unknown")
    return OracleResult("validated", trace=tuple(trace))

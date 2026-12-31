"""Validate small Python boundary cases without importing candidate code."""

import ast
from dataclasses import dataclass
import operator
import re

from .cache import ANALYSIS_CACHE, parsed_ast
from .repository import Source


Scalar = bool | int | str | None
COMPARE = {ast.Lt: operator.lt, ast.LtE: operator.le,
           ast.Gt: operator.gt, ast.GtE: operator.ge}
SYMBOL = {ast.Lt: "<", ast.LtE: "<=", ast.Gt: ">", ast.GtE: ">="}
REVERSED = {"<": ">", "<=": ">=", ">": "<", ">=": "<="}


@dataclass(frozen=True)
class Witness:
    source: Source
    function: str
    parameter: str
    start: int
    end: int
    argument: int
    comparison: str
    expected: Scalar
    alternative: Scalar
    branch_only: bool = False

    @property
    def evidence(self):
        return self.source.evidence(self.start, self.end)

    def question(self, project):
        if self.branch_only:
            return (f"In {project}, assuming execution reaches line {self.start} of "
                    f"`{self.source.path}` with `{self.parameter}` equal to the integer "
                    f"`{self.argument}`, does that if branch run?")
        return (f"In {project}, what exact value does the body of `{self.function}` "
                f"in `{self.source.path}` return when `{self.parameter}` is the integer "
                f"`{self.argument}`?")

    def check_guard(self, answer):
        body = answer.rstrip(".").strip("`").strip()
        if body.startswith("if ") and body.endswith(":"):
            body = body[3:-1]
        guard = re.fullmatch(r"([\w-]+(?:\([\w-]+\))?)\s*(<=|>=|<|>)\s*([\w-]+(?:\([\w-]+\))?)", body)
        if guard:
            left, comparison, right = guard.groups()
            if right == self.parameter:
                left, right = right, left
                comparison = REVERSED[comparison]
            if left == self.parameter and re.fullmatch(r"-?[0-9]{1,13}", right):
                return comparison == self.comparison and int(right) == self.argument
        return None


def _integer(node):
    if isinstance(node, ast.Constant) and type(node.value) is int:
        return node.value
    if isinstance(node, ast.UnaryOp) and isinstance(node.op, ast.USub):
        if isinstance(node.operand, ast.Constant) and type(node.operand.value) is int:
            return -node.operand.value
    return None


_FLIP_COMPARE = {ast.Lt: ast.Gt, ast.LtE: ast.GtE, ast.Gt: ast.Lt, ast.GtE: ast.LtE}


def _len_subject(node):
    if (isinstance(node, ast.Call) and isinstance(node.func, ast.Name)
            and node.func.id == "len" and len(node.args) == 1 and not node.keywords
            and isinstance(node.args[0], ast.Name)):
        return f"len({node.args[0].id})"
    return None


def _shadows_len(tree, function):
    for node in tree.body:
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)) and node.name == "len":
            return True
        if isinstance(node, (ast.Import, ast.ImportFrom)):
            if any((alias.asname or alias.name.split(".")[0]) == "len" for alias in node.names):
                return True
        if isinstance(node, ast.Assign):
            for target in node.targets:
                if isinstance(target, ast.Name) and target.id == "len":
                    return True
        if isinstance(node, ast.AnnAssign) and isinstance(node.target, ast.Name) and node.target.id == "len":
            return True
    all_args = (function.args.posonlyargs + function.args.args + function.args.kwonlyargs
                + ([function.args.vararg] if function.args.vararg else [])
                + ([function.args.kwarg] if function.args.kwarg else []))
    if any(arg.arg == "len" for arg in all_args):
        return True
    for node in ast.walk(function):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)) and node.name == "len":
            return True
        if isinstance(node, ast.Name) and isinstance(node.ctx, ast.Store) and node.id == "len":
            return True
        if isinstance(node, (ast.Import, ast.ImportFrom)):
            if any((alias.asname or alias.name.split(".")[0]) == "len" for alias in node.names):
                return True
    return False


def _condition(node, allow_len=True):
    if not isinstance(node, ast.Compare) or len(node.ops) != 1:
        return None
    comparison = type(node.ops[0])
    if comparison not in COMPARE:
        return None
    if isinstance(node.left, ast.Name):
        boundary = _integer(node.comparators[0])
        if boundary is not None and abs(boundary) <= 10**12:
            return node.left.id, comparison, boundary
    elif isinstance(node.comparators[0], ast.Name):
        boundary = _integer(node.left)
        if boundary is not None and abs(boundary) <= 10**12:
            return node.comparators[0].id, _FLIP_COMPARE[comparison], boundary
    elif allow_len:
        left_len = _len_subject(node.left)
        if left_len is not None:
            boundary = _integer(node.comparators[0])
            if boundary is not None and 0 <= boundary <= 10**12:
                return left_len, comparison, boundary
        right_len = _len_subject(node.comparators[0])
        if right_len is not None:
            boundary = _integer(node.left)
            if boundary is not None and 0 <= boundary <= 10**12:
                return right_len, _FLIP_COMPARE[comparison], boundary
    return None


def _literal_return(node):
    if not isinstance(node, ast.Return):
        return False, None
    if node.value is None:
        return True, None
    if isinstance(node.value, ast.Constant):
        value = node.value.value
        if value is None or type(value) is bool:
            return True, value
        if type(value) is str and len(value) <= 48 and value.isprintable():
            return True, value
    value = _integer(node.value)
    return (True, value) if value is not None and abs(value) <= 10**12 else (False, None)


def _validate(function, source, allow_len=True):
    args = function.args
    parameters = args.posonlyargs + args.args
    if (function.decorator_list or len(parameters) != 1 or args.vararg or args.kwarg
            or args.kwonlyargs or args.defaults):
        return None
    parameter = parameters[0].arg
    body = function.body[1:] if ast.get_docstring(function, clean=False) is not None else function.body
    if len(body) == 1 and isinstance(body[0], ast.Return):
        if isinstance(body[0].value, ast.IfExp):
            true_known, on_true = _literal_return(ast.Return(value=body[0].value.body))
            false_known, on_false = _literal_return(ast.Return(value=body[0].value.orelse))
            if not true_known or not false_known:
                return None
            condition = _condition(body[0].value.test, allow_len=allow_len)
        else:
            condition = _condition(body[0].value, allow_len=allow_len)
            on_true, on_false = True, False
    elif body and isinstance(body[0], ast.If):
        branch = body[0]
        tail = branch.orelse if len(body) == 1 else body[1:] if not branch.orelse else []
        if len(branch.body) != 1 or len(tail) != 1:
            return None
        true_known, on_true = _literal_return(branch.body[0])
        false_known, on_false = _literal_return(tail[0])
        if not true_known or not false_known:
            return None
        condition = _condition(branch.test, allow_len=allow_len)
    else:
        return None
    if (condition is None or condition[0] not in (parameter, f"len({parameter})")
            or (type(on_true) is type(on_false) and on_true == on_false)):
        return None

    return _boundary(source, function.name, body[0].lineno, body[-1].end_lineno,
                     condition, on_true, on_false)


def _boundary(source, function, start, end, condition, on_true, on_false, branch_only=False):
    parameter, comparison, argument = condition
    # Strict and inclusive interpretations only disagree when both operands are equal.
    expected_true = COMPARE[comparison](argument, argument)
    switched_true = comparison in (ast.Lt, ast.Gt)
    if expected_true == switched_true:
        return None
    expected = on_true if expected_true else on_false
    alternative = on_true if switched_true else on_false
    return Witness(source, function, parameter, start, end, argument, SYMBOL[comparison],
                   expected, alternative, branch_only)


def witnesses(source):
    if not source.path.endswith(".py"):
        return []
    cache_key = ANALYSIS_CACHE.key("py_witness", source.repo, source.path, "", source.text)
    return list(ANALYSIS_CACHE.get_or_compute(cache_key, lambda: _extract_witnesses(source)))


def _extract_witnesses(source):
    try:
        tree = parsed_ast(source.text)
    except (SyntaxError, ValueError, RecursionError):
        return []
    definitions = {}
    for node in tree.body:
        if isinstance(node, ast.FunctionDef):
            definitions.setdefault(node.name, []).append(node)
    found = []
    for functions in definitions.values():
        if len(functions) == 1:
            function = functions[0]
            allow_len = not _shadows_len(tree, function)
            witness = _validate(function, source, allow_len=allow_len)
            if witness is not None:
                found.append(witness)
            for node in function.body:
                if not isinstance(node, ast.If) or (witness and node.lineno == witness.start):
                    continue
                condition = _condition(node.test, allow_len=allow_len)
                if condition is not None:
                    found.append(_boundary(source, function.name, node.lineno, node.test.end_lineno,
                                           condition, True, False, branch_only=True))
    return found


def prediction(answer, branch_only=False):
    """Read a single explicit literal prediction and leave other prose undecided."""
    answer = answer.strip()
    if not answer or len(answer) > 128 or "\n" in answer or "\r" in answer:
        return None
    if branch_only:
        word = answer.rstrip(".").casefold()
        if word in {"yes", "true", "no", "false"}:
            return bool, word in {"yes", "true"}
        return None
    match = re.fullmatch(
        r"(?:(?i:it returns?|returns?)\s+)?(?:`([^`]+)`|(.+?))\.?[,]?", answer
    )
    if match is None:
        return None
    value = match[1] or match[2]
    if value.lower() in {"true", "false", "none"}:
        value = value.lower().title()
    try:
        literal = ast.parse(value, mode="eval").body
    except (SyntaxError, ValueError, RecursionError):
        return None
    known, result = _literal_return(ast.Return(value=literal))
    return (type(result), result) if known else None

"""Typed, finite Python transition bodies used by the witness planner."""

import ast
from dataclasses import dataclass
from enum import Enum
import hashlib
from itertools import islice
import json
import operator

from .cache import BlobAnalysisCache, parsed_ast
from .repository import Source

_COMPILE_CACHE = BlobAnalysisCache(max_entries=256)


Scalar = bool | int | str | None
MAX_SOURCE_BYTES = 64 * 1024
MAX_FUNCTIONS = 32
MAX_FUNCTION_NODES = 128
MAX_EVENT_VALUES = 48
MAX_INTEGER = 10**12


class Unsupported(ValueError):
    """The source is outside this transition fragment."""


class Unknown(Enum):
    VALUE = "unknown"


UNKNOWN = Unknown.VALUE
Observation = Scalar | Unknown


class Field(Enum):
    STATE = "state"
    EVENT = "event"


class Operator(Enum):
    LT = "<"
    LE = "<="
    GT = ">"
    GE = ">="
    EQ = "=="
    NE = "!="


@dataclass(frozen=True)
class Comparison:
    field: Field
    operation: Operator
    value: Scalar


@dataclass(frozen=True)
class BooleanField:
    field: Field


@dataclass(frozen=True)
class Negation:
    expression: "Predicate"


@dataclass(frozen=True)
class Junction:
    conjunction: bool
    expressions: tuple["Predicate", ...]


Predicate = Comparison | BooleanField | Negation | Junction


@dataclass(frozen=True)
class Return:
    value: Scalar | Field


@dataclass(frozen=True)
class Branch:
    predicate: Predicate
    body: tuple["Instruction", ...]
    otherwise: tuple["Instruction", ...]


Instruction = Return | Branch


class Hypothesis(Enum):
    RETAIN_STATE = "Carried state and original guards"
    RESET_ON_FALLTHROUGH = "Use the initial state on paths that retain state"
    INITIAL_STATE_GUARDS = "Evaluate state-dependent guards using the initial state"


@dataclass(frozen=True)
class BehaviorAtom:
    identifier: str
    source: Source
    revision: str
    function: str
    start: int
    end: int
    initial_span: tuple[int, int]
    event_domain_span: tuple[int, int] | None
    initial: Scalar
    alphabet: tuple[Scalar, ...]
    program: tuple[Instruction, ...]
    hypotheses: tuple[Hypothesis, ...]

    @property
    def evidence(self):
        return (
            self.source.evidence(self.start, self.end),
            self.source.evidence(*self.initial_span),
            *((self.source.evidence(*self.event_domain_span),) if self.event_domain_span else ()),
        )


@dataclass(frozen=True)
class CompiledTransition:
    atom: BehaviorAtom
    original: ast.FunctionDef


OPERATORS = {
    ast.Lt: Operator.LT, ast.LtE: Operator.LE,
    ast.Gt: Operator.GT, ast.GtE: Operator.GE,
    ast.Eq: Operator.EQ, ast.NotEq: Operator.NE,
}
COMPARE = {
    Operator.LT: operator.lt, Operator.LE: operator.le,
    Operator.GT: operator.gt, Operator.GE: operator.ge,
    Operator.EQ: operator.eq, Operator.NE: operator.ne,
}
ORDERED = {Operator.LT, Operator.LE, Operator.GT, Operator.GE}


def _literal(node) -> Scalar:
    if isinstance(node, ast.Constant):
        value = node.value
    elif (isinstance(node, ast.UnaryOp) and isinstance(node.op, (ast.UAdd, ast.USub))
          and isinstance(node.operand, ast.Constant) and type(node.operand.value) is int):
        value = -node.operand.value if isinstance(node.op, ast.USub) else node.operand.value
    else:
        raise Unsupported("expected a scalar literal")
    if value is None or type(value) is bool:
        return value
    if type(value) is int and abs(value) <= MAX_INTEGER:
        return value
    if type(value) is str and len(value) <= 48 and (not value or value.isprintable()):
        return value
    raise Unsupported("literal outside the supported domain")


def key(value: Observation):
    """Prevent bool/int aliasing in modeled states and result comparisons."""
    return type(value).__name__, value


def _targets(node):
    if isinstance(node, (ast.Assign, ast.Delete)):
        return node.targets
    if isinstance(node, (ast.AnnAssign, ast.AugAssign)):
        return (node.target,)
    return ()


def _touches(target, name):
    if isinstance(target, ast.Name):
        return target.id == name
    if isinstance(target, (ast.Tuple, ast.List)):
        return any(_touches(item, name) for item in target.elts)
    if isinstance(target, (ast.Attribute, ast.Subscript, ast.Starred)):
        return _touches(target.value, name)
    return False


def _declaration(tree, name):
    matches = []
    for node in tree.body:
        targets = _targets(node)
        if any(_touches(target, name) for target in targets):
            if (not isinstance(node, (ast.Assign, ast.AnnAssign)) or len(targets) != 1
                    or not isinstance(targets[0], ast.Name) or node.value is None):
                raise Unsupported("expected an unmodified named declaration")
            matches.append((node.value, (node.lineno, node.end_lineno)))
    if len(matches) > 1:
        raise Unsupported("repeated declaration")
    return matches[0] if matches else None


class Compiler:
    def __init__(self, state, event):
        self.names = {state: Field.STATE, event: Field.EVENT}
        self.comparisons: list[Comparison] = []
        self.boolean_fields: set[Field] = set()
        self.state_returns: list[Scalar] = []
        self.retains_state = False

    def predicate(self, node) -> Predicate:
        if isinstance(node, ast.Compare) and len(node.ops) == 1:
            if not isinstance(node.left, ast.Name):
                raise Unsupported("comparison requires a local input")
            field = self.names.get(node.left.id)
            operation = OPERATORS.get(type(node.ops[0]))
            if field is None or operation is None:
                raise Unsupported("unsupported comparison")
            test = Comparison(field, operation, _literal(node.comparators[0]))
            self.comparisons.append(test)
            return test
        if isinstance(node, ast.Name) and node.id in self.names:
            field = self.names[node.id]
            self.boolean_fields.add(field)
            return BooleanField(field)
        if isinstance(node, ast.UnaryOp) and isinstance(node.op, ast.Not):
            return Negation(self.predicate(node.operand))
        if isinstance(node, ast.BoolOp) and isinstance(node.op, (ast.And, ast.Or)):
            return Junction(isinstance(node.op, ast.And), tuple(map(self.predicate, node.values)))
        raise Unsupported("unsupported predicate")

    def block(self, body) -> tuple[Instruction, ...]:
        compiled = []
        for node in body:
            if isinstance(node, ast.If):
                compiled.append(Branch(self.predicate(node.test), self.block(node.body), self.block(node.orelse)))
            elif isinstance(node, ast.Return):
                if isinstance(node.value, ast.Name) and self.names.get(node.value.id) is Field.STATE:
                    self.retains_state = True
                    compiled.append(Return(Field.STATE))
                else:
                    value = _literal(node.value) if node.value is not None else None
                    self.state_returns.append(value)
                    compiled.append(Return(value))
            else:
                raise Unsupported("only branches and returns are in the transition fragment")
        return tuple(compiled)


def _must_return(instructions):
    return any(isinstance(item, Return) or
               (_must_return(item.body) and _must_return(item.otherwise)) for item in instructions)


def _event_domain(compiler, declaration):
    tests = [item for item in compiler.comparisons if item.field is Field.EVENT]
    literals = [item.value for item in tests]
    if declaration:
        value, _ = declaration
        if not isinstance(value, (ast.List, ast.Tuple)) or not value.elts:
            raise Unsupported("event alphabet must be a nonempty list or tuple")
        if len(value.elts) > MAX_EVENT_VALUES:
            raise Unsupported("event alphabet exceeds the limit")
        explicit = [_literal(element) for element in value.elts]
        events = set(explicit)
        kinds = {type(element) for element in explicit}
    else:
        kinds = {type(value) for value in literals}
        if Field.EVENT in compiler.boolean_fields:
            kinds.add(bool)
        if len(kinds) != 1:
            raise Unsupported("event type needs a single literal type")
        kind, = kinds
        if kind is int:
            events = {value + delta for value in literals for delta in (-1, 0, 1)}
        elif kind is str:
            events = set(literals)
            neutral = ""
            while neutral in events:
                neutral += "_"
            events.add(neutral)
        elif kind is bool:
            events = {False, True}
        else:
            raise Unsupported("provide an explicit event alphabet for this type")
    if len(kinds) != 1 or len(events) > MAX_EVENT_VALUES:
        raise Unsupported("event alphabet exceeds the supported domain")
    kind, = kinds
    if Field.EVENT in compiler.boolean_fields and kind is not bool:
        raise Unsupported("native truth tests require a Boolean operand")
    if any(test.operation in ORDERED and (kind is not int or type(test.value) is not int)
           for test in tests):
        raise Unsupported("ordered predicates require integer operands")
    return tuple(sorted(events, key=key))


def _compile_one(source, revision, tree, function):
    args = function.args
    parameters = args.posonlyargs + args.args
    if (len(parameters) != 2 or function.decorator_list or args.vararg or args.kwarg or
            args.kwonlyargs):
        raise Unsupported("transition needs two required positional parameters")
    if any(_touches(target, function.name) for node in tree.body for target in _targets(node)):
        raise Unsupported("transition name is rebound")
    if len(list(islice(ast.walk(function), MAX_FUNCTION_NODES + 1))) > MAX_FUNCTION_NODES:
        raise Unsupported("transition AST exceeds the limit")
    initial_decl = _declaration(tree, f"INITIAL_{function.name.upper()}_STATE")
    if initial_decl is None:
        initial_decl = _declaration(tree, "INITIAL_STATE")
    if initial_decl is None:
        if len(args.defaults) == 2:
            initial_decl = (args.defaults[0], (function.lineno, function.lineno))
        else:
            raise Unsupported("initial state needs an explicit literal declaration")
    elif args.defaults:
        raise Unsupported("transition needs two required positional parameters")
    initial = _literal(initial_decl[0])
    events_decl = _declaration(tree, f"{function.name.upper()}_EVENTS")
    if events_decl is None:
        events_decl = _declaration(tree, "EVENTS")

    compiler = Compiler(*(arg.arg for arg in parameters))
    body = function.body
    if ast.get_docstring(function, clean=False) is not None:
        body = body[1:]
    program = compiler.block(body)
    if not _must_return(program):
        raise Unsupported("every path must return explicitly")
    state_tests = [item for item in compiler.comparisons if item.field is Field.STATE]
    state_kinds = {type(value) for value in (initial, *compiler.state_returns)}
    if Field.STATE in compiler.boolean_fields and state_kinds != {bool}:
        raise Unsupported("native truth tests require a Boolean state")
    if any(test.operation in ORDERED and (state_kinds != {int} or type(test.value) is not int)
           for test in state_tests):
        raise Unsupported("ordered state predicates require integer operands")
    hypotheses = []
    if compiler.retains_state:
        hypotheses.append(Hypothesis.RESET_ON_FALLTHROUGH)
    if state_tests or Field.STATE in compiler.boolean_fields:
        hypotheses.append(Hypothesis.INITIAL_STATE_GUARDS)
    if not hypotheses:
        raise Unsupported("no supported alternative model")
    alphabet = _event_domain(compiler, events_decl)
    identity = stable_id("atom", source.repo, revision, source.path, function.name,
                         function.lineno, function.end_lineno)
    atom = BehaviorAtom(identity, source, revision, function.name, function.lineno,
                        function.end_lineno, initial_decl[1],
                        events_decl[1] if events_decl else None, initial, alphabet,
                        program, tuple(hypotheses))
    return CompiledTransition(atom, function)


def stable_id(*parts) -> str:
    canonical = json.dumps(parts, ensure_ascii=True, separators=(",", ":"), allow_nan=False)
    return hashlib.sha256(canonical.encode("ascii")).hexdigest()


def _compile_transitions_uncached(source: Source, revision: str) -> tuple[CompiledTransition, ...]:
    if not source.path.endswith(".py") or len(source.text) > MAX_SOURCE_BYTES:
        return ()
    try:
        if len(source.text.encode("utf-8")) > MAX_SOURCE_BYTES:
            return ()
        tree = parsed_ast(source.text)
    except (SyntaxError, ValueError, RecursionError):
        return ()
    names = {}
    for node in tree.body:
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            names.setdefault(node.name, []).append(node)
    found = []
    for name in islice(names, MAX_FUNCTIONS):
        definitions = names[name]
        if len(definitions) != 1 or not isinstance(definitions[0], ast.FunctionDef):
            continue
        try:
            found.append(_compile_one(source, revision, tree, definitions[0]))
        except (Unsupported, RecursionError):
            continue
    return tuple(found)


def compile_transitions(source: Source, revision: str) -> list[CompiledTransition]:
    if not source.path.endswith(".py") or len(source.text) > MAX_SOURCE_BYTES:
        return []
    cache_key = _COMPILE_CACHE.key(
        "compile_transitions", source.repo, source.path, revision, source.text,
    )
    return list(_COMPILE_CACHE.get_or_compute(
        cache_key, lambda: _compile_transitions_uncached(source, revision),
    ))


def _matches(predicate, state, event) -> bool:
    match predicate:
        case Comparison(field, operation, value):
            return COMPARE[operation](state if field is Field.STATE else event, value)
        case BooleanField(field):
            return bool(state if field is Field.STATE else event)
        case Negation(expression):
            return not _matches(expression, state, event)
        case Junction(conjunction, expressions):
            children = (_matches(child, state, event) for child in expressions)
            return all(children) if conjunction else any(children)
    raise TypeError("unsupported predicate")


def advance(atom: BehaviorAtom, state: Scalar, event: Scalar, hypothesis: Hypothesis) -> Observation:
    if type(event) is not type(atom.alphabet[0]) or event not in atom.alphabet:
        return UNKNOWN
    guard_state = atom.initial if hypothesis is Hypothesis.INITIAL_STATE_GUARDS else state
    carried_state = atom.initial if hypothesis is Hypothesis.RESET_ON_FALLTHROUGH else state

    def run(instructions):
        for instruction in instructions:
            if isinstance(instruction, Return):
                return carried_state if instruction.value is Field.STATE else instruction.value
            branch = instruction.body if _matches(instruction.predicate, guard_state, event) else instruction.otherwise
            result = run(branch)
            if result is not UNKNOWN:
                return result
        return UNKNOWN

    return run(atom.program)

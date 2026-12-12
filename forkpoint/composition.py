"""Bounded Python experiments over source-resolved pure function definitions."""

import ast
from collections import deque
from dataclasses import dataclass
from hashlib import sha256
import operator
from itertools import islice
from pathlib import PurePosixPath
import re
from time import monotonic

from .cache import ANALYSIS_CACHE, parsed_ast
from .composition_proof import confirm_calls
from .repository import Source
from .witness import COMPARE, SYMBOL, Scalar, Witness

MAX_INTEGER = 10**12
MAX_DEPTH = 5
MAX_MODULES = 24
MAX_SNAPSHOT_SOURCES = 48
MAX_SOURCE_BYTES = 64 * 1024
MAX_MODULE_NODES = 2400
MAX_SCENARIOS = 64
MAX_SUGGESTED_INPUTS = 16
MAX_EXECUTION_STEPS = 256
MAX_BATCH_STEPS = 24_000
MAX_WITNESSES = 16
MAX_TIME_S = 0.20
BUILTIN_ANNOTATIONS = frozenset({"int", "bool", "str"})
SAMPLE_RADIUS = 8
LIMITS = (
    f"Entry inputs include integers from -{SAMPLE_RADIUS} to {SAMPLE_RADIUS} and near source literals.",
    f"At most {MAX_SUGGESTED_INPUTS} additional inputs are suggested by observed comparison differences.",
    f"At most {MAX_SCENARIOS} inputs per entry, {MAX_DEPTH} call frames and "
    f"{MAX_EXECUTION_STEPS} interpreted nodes per run.",
    f"Each scan is bounded to {MAX_MODULES} modules, {MAX_BATCH_STEPS} interpreted nodes "
    "and a local time budget.",
    "First distinguishing sample in deterministic order. The finite search leaves other inputs unknown.",
)
ASSUMPTIONS = (
    f"Entry arguments and intermediate integer magnitudes are at most {MAX_INTEGER}.",
    "Evaluation uses the cited definitions and static bindings without runtime modification.",
    "A relative import resolves to the cited sibling file without other package initialization effects.",
)
ARITHMETIC = {ast.Add: operator.add, ast.Sub: operator.sub, ast.Mult: operator.mul}
RIVALS = {ast.Lt: ast.LtE, ast.LtE: ast.Lt, ast.Gt: ast.GtE, ast.GtE: ast.Gt}


class Unsupported(ValueError):
    """No conclusion is licensed for the requested syntax or input."""


class ScanLimit(Unsupported):
    """The scan's shared work limit has been reached."""


@dataclass(frozen=True)
class FunctionSummary:
    source: Source
    revision: str
    source_sha256: str
    function: str
    start: int
    end: int
    parameters: tuple[str, ...]
    calls: tuple[str, ...]

    @property
    def evidence(self):
        return self.source.evidence(self.start, self.end)


@dataclass(frozen=True)
class CallObservation:
    summary: FunctionSummary
    arguments: tuple[Scalar, ...]
    result: Scalar


@dataclass(frozen=True)
class ChangedGuard:
    source: Source
    line: int
    column: int
    original: str
    replacement: str


@dataclass(frozen=True)
class CompositionWitness(Witness):
    """A source-bound reference and single-site comparison rival."""

    revision: str = ""
    reference_calls: tuple[CallObservation, ...] = ()
    alternative_calls: tuple[CallObservation, ...] = ()
    changed_guard: ChangedGuard | None = None

    @property
    def evidence_refs(self):
        spans = {}
        for observation in (*self.reference_calls, *self.alternative_calls):
            summary = observation.summary
            spans[(summary.source.path, summary.start, summary.end)] = summary.evidence
        return tuple(spans.values())

    @property
    def assumptions(self):
        return ASSUMPTIONS

    @property
    def search_limits(self):
        return LIMITS

    @property
    def validation_method(self):
        return "Bounded source interpreter and dependency-order frame replay agree on both outcomes."

    def question(self, project):
        return (
            f"In {project}, assuming the cited definitions and bindings, with no package initialization effects, what exact "
            f"value does `{self.function}` in `{self.source.path}` return when "
            f"`{self.parameter}` is the integer `{self.argument}`?"
        )

    def check_guard(self, answer):
        # Outcome evidence alone never identifies which internal comparison caused it.
        return None


@dataclass(frozen=True)
class _Definition:
    summary: FunctionSummary
    node: ast.FunctionDef


@dataclass(frozen=True)
class _Guard:
    definition: _Definition
    node: ast.Compare


@dataclass
class _Module:
    definitions: dict[str, _Definition]
    imports: dict[str, tuple[str, str]]
    inert: bool


def _module(source, revision):
    if (len(source.text) > MAX_SOURCE_BYTES
            or len(source.text.encode("utf-8")) > MAX_SOURCE_BYTES
            or not source.path.endswith(".py")):
        raise Unsupported("source outside Python bounds")
    path = PurePosixPath(source.path)
    if (path.is_absolute() or path.as_posix() != source.path
            or any(not part.isidentifier() for part in (*path.parts[:-1], path.stem))):
        raise Unsupported("unmodeled module path")
    tree = parsed_ast(source.text)
    body = tree.body[1:] if ast.get_docstring(tree, clean=False) is not None else tree.body
    if body and _future_annotations(body[0]):
        body = body[1:]
    for statement in body:
        if not (isinstance(statement, ast.FunctionDef)
                or (isinstance(statement, ast.ImportFrom) and statement.level == 1 and statement.module
                    and statement.module.isidentifier() and path.parent.parts)):
            raise Unsupported("module has executable or unresolved top-level bindings")
    if len(list(islice(ast.walk(tree), MAX_MODULE_NODES + 1))) > MAX_MODULE_NODES:
        raise Unsupported("module too large")
    # The parser allows some invalid bindings and control flow. Check syntax
    # without importing the module or executing the discarded code object.
    compile(tree, source.path, "exec", dont_inherit=True)
    module = _Module({}, {}, not body)
    names = set()
    annotation_names = set()
    digest = sha256(source.text.encode("utf-8")).hexdigest()
    for statement in body:
        if isinstance(statement, ast.FunctionDef):
            if statement.name in names:
                raise Unsupported("ambiguous module binding")
            names.add(statement.name)
            args = statement.args
            parameters = args.posonlyargs + args.args + args.kwonlyargs
            annotations = [item.annotation for item in (*parameters, args.vararg, args.kwarg) if item]
            annotations.append(statement.returns)
            if (statement.decorator_list or not all(map(_simple_annotation, annotations))
                    or args.defaults or any(args.kw_defaults) or getattr(statement, "type_params", ())):
                raise Unsupported("function binding can execute unmodeled definition-time expressions")
            annotation_names.update(item.id for item in annotations if isinstance(item, ast.Name))
            definition = _definition(source, revision, digest, statement)
            if definition:
                module.definitions[statement.name] = definition
        elif (isinstance(statement, ast.ImportFrom) and statement.level == 1 and statement.module
              and statement.module.isidentifier() and path.parent.parts):
            target = (path.parent / (statement.module + ".py")).as_posix()
            for item in statement.names:
                name = item.asname or item.name
                if name in names or not item.name.isidentifier():
                    raise Unsupported("ambiguous import binding")
                names.add(name)
                module.imports[name] = (target, item.name)
        else:
            raise Unsupported("module has executable or unresolved top-level bindings")
    if names & annotation_names:
        raise Unsupported("a module binding shadows an annotation builtin")
    return module


def _future_annotations(statement):
    return (isinstance(statement, ast.ImportFrom) and statement.level == 0
            and statement.module == "__future__" and len(statement.names) == 1
            and statement.names[0].name == "annotations" and not statement.names[0].asname)


def _simple_annotation(node):
    return (node is None or isinstance(node, ast.Name) and node.id in BUILTIN_ANNOTATIONS
            or isinstance(node, ast.Constant) and (node.value is None or type(node.value) is str))


_FUNCTION_NODES = (
    ast.FunctionDef, ast.arguments, ast.arg, ast.If, ast.Return, ast.Assign, ast.Expr,
    ast.Load, ast.Store, ast.Name, ast.Constant, ast.UnaryOp, ast.Not, ast.UAdd, ast.USub,
    ast.BinOp, ast.BoolOp, ast.And, ast.Or, ast.IfExp, ast.Compare, ast.Call,
    *ARITHMETIC, *COMPARE, ast.Eq, ast.NotEq,
)


def _definition(source, revision, digest, node):
    args = node.args
    positional = args.posonlyargs + args.args
    if not 1 <= len(positional) <= 4 or args.vararg or args.kwarg or args.kwonlyargs:
        return None
    parameters = tuple(arg.arg for arg in positional)
    local_names = set(parameters)
    calls = set()
    for item in ast.walk(node):
        if not isinstance(item, _FUNCTION_NODES) or isinstance(item, ast.FunctionDef) and item is not node:
            return None
        if isinstance(item, ast.Expr) and (item is not node.body[0] or ast.get_docstring(node, clean=False) is None):
            return None
        if isinstance(item, ast.Assign):
            if len(item.targets) != 1 or not isinstance(item.targets[0], ast.Name):
                return None
            local_names.add(item.targets[0].id)
        if isinstance(item, ast.Call):
            if not isinstance(item.func, ast.Name) or item.keywords or len(item.args) > 4:
                return None
            calls.add(item.func.id)
        if isinstance(item, ast.Compare) and len(item.ops) != 1:
            return None
    if len(set(parameters)) != len(parameters) or calls & local_names:
        return None
    summary = FunctionSummary(
        source, revision, digest, node.name, node.lineno, node.end_lineno, parameters, tuple(sorted(calls)),
    )
    return _Definition(summary, node)


def _scalar(value):
    if value is None or type(value) is bool:
        return value
    if type(value) is int and abs(value) <= MAX_INTEGER:
        return value
    if type(value) is str and len(value) <= 48 and value.isprintable():
        return value
    raise Unsupported("value outside modeled scalar domain")


def _integer(value):
    if type(value) is not int:
        raise Unsupported("operation requires primitive integer operands")
    return value


@dataclass
class _Budget:
    deadline: float
    steps: int = MAX_BATCH_STEPS

    def tick(self):
        self.steps -= 1
        if self.steps < 0 or monotonic() >= self.deadline:
            raise ScanLimit("shared scan budget exhausted")


class _Interpreter:
    def __init__(self, modules, budget, changed=None):
        self.modules = modules
        self.budget = budget
        self.changed = changed
        self.calls = []
        self.guards = []
        self.distances = {}
        self.frames = []
        self.steps = MAX_EXECUTION_STEPS

    def _tick(self):
        self.budget.tick()
        self.steps -= 1
        if self.steps < 0:
            raise Unsupported("evaluation exceeds local step bounds")

    def run(self, definition, arguments):
        self._tick()
        summary = definition.summary
        frame = (summary.source.path, summary.function)
        if (frame in self.frames or len(self.frames) >= MAX_DEPTH
                or len(arguments) != len(summary.parameters)):
            raise Unsupported("recursive, deep or mismatched call")
        self.frames.append(frame)
        try:
            body = definition.node.body
            if ast.get_docstring(definition.node, clean=False) is not None:
                body = body[1:]
            returned, value = self._body(definition, body, dict(zip(summary.parameters, arguments)))
        finally:
            self.frames.pop()
        if not returned:
            raise Unsupported("implicit return outside modeled fragment")
        self.calls.append(CallObservation(summary, arguments, value))
        return value

    def _body(self, definition, statements, environment):
        for statement in statements:
            self._tick()
            if isinstance(statement, ast.Return):
                return True, self._expr(definition, statement.value, environment)
            if isinstance(statement, ast.Assign):
                environment[statement.targets[0].id] = self._expr(definition, statement.value, environment)
            elif isinstance(statement, ast.If):
                branch = statement.body if self._expr(definition, statement.test, environment) else statement.orelse
                returned, value = self._body(definition, branch, environment)
                if returned:
                    return True, value
            else:
                raise Unsupported("unsupported statement")
        return False, None

    def _resolve(self, definition, name):
        source = definition.summary.source
        module = self.modules[source.path]
        if name in module.definitions:
            return module.definitions[name]
        imported = module.imports.get(name)
        if imported:
            path, exported = imported
            target = self.modules.get(path)
            competing_package = str(PurePosixPath(path).with_suffix("") / "__init__.py")
            if target and exported in target.definitions and competing_package not in self.modules:
                return target.definitions[exported]
        raise Unsupported("callee has no unique supported static definition")

    def _expr(self, definition, node, environment):
        self._tick()
        if node is None:
            return None
        if isinstance(node, ast.Constant):
            return _scalar(node.value)
        if isinstance(node, ast.Name) and node.id in environment:
            return environment[node.id]
        if isinstance(node, ast.Call):
            callee = self._resolve(definition, node.func.id)
            arguments = tuple(self._expr(definition, item, environment) for item in node.args)
            return self.run(callee, arguments)
        if isinstance(node, ast.BinOp):
            left = _integer(self._expr(definition, node.left, environment))
            right = _integer(self._expr(definition, node.right, environment))
            return _scalar(ARITHMETIC[type(node.op)](left, right))
        if isinstance(node, ast.UnaryOp):
            value = self._expr(definition, node.operand, environment)
            if isinstance(node.op, ast.Not):
                return not value
            return -_integer(value) if isinstance(node.op, ast.USub) else _integer(value)
        if isinstance(node, ast.BoolOp):
            stop_when = isinstance(node.op, ast.Or)
            for expression in node.values:
                value = self._expr(definition, expression, environment)
                if bool(value) == stop_when:
                    break
            return value
        if isinstance(node, ast.IfExp):
            branch = node.body if self._expr(definition, node.test, environment) else node.orelse
            return self._expr(definition, branch, environment)
        if isinstance(node, ast.Compare):
            return self._compare(definition, node, environment)
        raise Unsupported("unsupported or unbound expression")

    def _compare(self, definition, node, environment):
        left = _integer(self._expr(definition, node.left, environment))
        right = _integer(self._expr(definition, node.comparators[0], environment))
        operation = type(node.ops[0])
        if operation in RIVALS and self.changed is None:
            site = definition.summary.source.path, node.lineno, node.col_offset
            self.distances.setdefault(site, []).append(left - right)
        if operation in RIVALS and left == right:
            guard = _Guard(definition, node)
            if guard not in self.guards:
                self.guards.append(guard)
            if self.changed == guard:
                operation = RIVALS[operation]
        if operation is ast.Eq:
            return left == right
        if operation is ast.NotEq:
            return left != right
        return COMPARE[operation](left, right)


def _candidate_inputs(inputs, definition, modules, budget):
    pending = deque(inputs)
    seen = set(inputs)
    observations = {}
    proposals = 0
    for _ in range(MAX_SCENARIOS):
        if not pending:
            return
        argument = pending.popleft()
        reference = _Interpreter(modules, budget)
        try:
            expected = reference.run(definition, (argument,))
        except ScanLimit:
            raise
        except Unsupported:
            continue
        yield argument, expected, reference
        for site, distances in reference.distances.items():
            if len(distances) != 1 or proposals >= MAX_SUGGESTED_INPUTS:
                continue
            distance = distances[0]
            previous = observations.setdefault(site, (argument, distance))
            prior_argument, prior_distance = previous
            delta = distance - prior_distance
            if delta == 0:
                continue
            offset, remainder = divmod(-distance * (argument - prior_argument), delta)
            if remainder:
                continue
            proposed = argument + offset
            if abs(proposed) <= MAX_INTEGER and proposed not in seen:
                seen.add(proposed)
                pending.appendleft(proposed)
                proposals += 1


def _witness(modules, definition, inputs, budget):
    summary = definition.summary
    for argument, expected, reference in _candidate_inputs(inputs, definition, modules, budget):
        if len({(call.summary.source.path, call.summary.function) for call in reference.calls}) < 2:
            continue
        for guard in reference.guards:
            if guard.definition is definition:
                continue
            counterfactual = _Interpreter(modules, budget, changed=guard)
            try:
                alternative = counterfactual.run(definition, (argument,))
            except ScanLimit:
                raise
            except Unsupported:
                continue
            if type(expected) is type(alternative) and expected == alternative:
                continue
            if not (confirm_calls(modules, definition, reference.calls, (argument,), expected, None,
                                  budget.tick)
                    and confirm_calls(modules, definition, counterfactual.calls, (argument,), alternative,
                                      guard, budget.tick)):
                continue
            operation = type(guard.node.ops[0])
            change = ChangedGuard(guard.definition.summary.source, guard.node.lineno, guard.node.col_offset,
                                  SYMBOL[operation], SYMBOL[RIVALS[operation]])
            return CompositionWitness(
                summary.source, summary.function, summary.parameters[0], summary.start, summary.end,
                argument, change.original, expected, alternative, False, summary.revision,
                tuple(reference.calls), tuple(counterfactual.calls), change,
            )
    return None


def _inputs(modules):
    samples = set(range(-SAMPLE_RADIUS, SAMPLE_RADIUS + 1))
    for module in modules.values():
        for definition in module.definitions.values():
            for node in ast.walk(definition.node):
                if isinstance(node, ast.Constant) and type(node.value) is int:
                    for index in {node.value, -node.value}:
                        samples.update(input_value for input_value in range(index - 1, index + 2)
                                       if abs(input_value) <= MAX_INTEGER)
    return sorted(samples, key=lambda value: (abs(value), value))[:MAX_SCENARIOS]


def composition_witnesses(sources, revision):
    """Find bounded distinguishing return observations in one pinned repository."""
    if (not isinstance(revision, str)
            or not re.fullmatch(r"(?:[0-9a-f]{40}|[0-9a-f]{64})", revision)):
        return ()
    sources = tuple(islice(sources, MAX_SNAPSHOT_SOURCES + 1))
    if len(sources) > MAX_SNAPSHOT_SOURCES or len({source.repo for source in sources}) != 1:
        return ()
    paths = {source.path for source in sources}
    if len(paths) != len(sources):
        return ()
    ordered_sources = sorted(sources, key=lambda item: item.path)
    bundle_digest = sha256(
        "\0".join(f"{s.path}:{sha256(s.text.encode('utf-8')).hexdigest()}" for s in ordered_sources).encode("utf-8")
    ).hexdigest()
    cache_key = ANALYSIS_CACHE.key(
        "composition_witnesses", ordered_sources[0].repo, ordered_sources[0].path,
        revision, ordered_sources[0].text, bundle_digest,
    )
    return ANALYSIS_CACHE.get_or_compute(
        cache_key, lambda: _composition_witnesses_uncached(ordered_sources, paths, revision),
    )


def _composition_witnesses_uncached(ordered_sources, paths, revision):
    deadline = monotonic() + MAX_TIME_S
    modules = {}
    for source in ordered_sources:
        if len(modules) >= MAX_MODULES or monotonic() >= deadline:
            break
        try:
            modules[source.path] = _module(source, revision)
        except (Unsupported, SyntaxError, UnicodeError, RecursionError, ValueError):
            continue
    resolved = {}
    while True:
        pending = {}
        for path, module in modules.items():
            if path in resolved:
                continue
            parent = PurePosixPath(path).parent
            initializers = [str(folder / "__init__.py") for folder in (parent, *parent.parents)]
            if module.imports and any(
                init in paths and (init not in modules or not modules[init].inert)
                for init in initializers
            ):
                continue
            if all(target in resolved and export in resolved[target].definitions
                   and str(PurePosixPath(target).with_suffix("") / "__init__.py") not in paths
                   for target, export in module.imports.values()):
                pending[path] = module
        if not pending or monotonic() >= deadline:
            break
        resolved.update(pending)
    modules = resolved
    budget = _Budget(deadline)
    found = []
    inputs = _inputs(modules)
    try:
        for module in modules.values():
            for definition in module.definitions.values():
                if definition.summary.calls and len(definition.summary.parameters) == 1:
                    candidate = _witness(modules, definition, inputs, budget)
                    if candidate:
                        found.append(candidate)
                    if len(found) >= MAX_WITNESSES:
                        return tuple(found)
    except ScanLimit:
        pass
    return tuple(found)

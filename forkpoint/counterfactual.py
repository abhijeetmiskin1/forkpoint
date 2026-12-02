"""Bounded Python counterfactuals validated against a pinned source body."""

import ast
from copy import deepcopy
from dataclasses import dataclass, replace
from itertools import islice, permutations

from . import oracle
from .oracle import OracleResult
from .repository import Source
from .semantics import (
    UNKNOWN, BehaviorAtom, CompiledTransition, Compiler, Hypothesis, Scalar, advance,
    compile_transitions, key, stable_id,
)
from .stateful import Scenario, SearchLimits, shortest_distinguishing


_OPERATORS = {"<": ast.Lt, "<=": ast.LtE, ">": ast.Gt, ">=": ast.GtE}
_SYMBOL = {operator: symbol for symbol, operator in _OPERATORS.items()}
_MAX_INTEGER = 10**12
_ORDER_TRIALS = 256
_LIMITS = SearchLimits(max_depth=4, max_pairs=64, max_steps=1024)


@dataclass(frozen=True)
class ThresholdChange:
    line: int
    column: int
    variable: str
    old_operator: str
    old_value: int
    new_operator: str
    new_value: int


@dataclass(frozen=True)
class CounterfactualCase:
    identifier: str
    atom: BehaviorAtom
    family: str
    requirement: str
    invariant: str
    original: Scenario
    changed: Scenario
    original_oracle: OracleResult
    changed_oracle: OracleResult
    bounds: tuple[str, ...]
    trials: int
    threshold: ThresholdChange | None = None

    @property
    def atom_id(self):
        return self.atom.identifier

    @property
    def source(self):
        return self.atom.source

    @property
    def evidence(self):
        return self.atom.evidence[0]

    @property
    def evidence_refs(self):
        return self.atom.evidence

    @property
    def expected(self):
        return self.changed_oracle.trace[-1]

    @property
    def alternative(self):
        return self.original_oracle.trace[-1]

    @property
    def assumptions(self):
        return (
            "Use the literal initial state unless the requirement changes it.",
            "Process each event with Python scalar values, carrying each returned state into the next call.",
            *self.bounds,
        )

    @property
    def validation_status(self):
        return self.changed_oracle.status

    @property
    def proposal_max_depth(self):
        return _LIMITS.max_depth

    def question(self, project):
        original = (f"`{self.atom.function}` in `{self.source.path}` from state "
                    f"`{self.original.initial!r}` with events `{self.original.render_events}`")
        return (f"In {project}, replay {original}, carrying each returned state forward. "
                f"{self.requirement} What final state would that change produce?")


@dataclass(frozen=True)
class AdaptationCheck:
    status: str
    scenario: Scenario | None = None
    target: OracleResult | None = None
    proposal: OracleResult | None = None
    work: int = 0
    limitation: str = "Only the fixed event alphabet and bounded reachable transition traces were tested."


def _typed_distinct(left, right):
    return key(left) != key(right)


def _validated(result, size):
    return result.status == "validated" and len(result.trace) == size


def _case(compiled, family, requirement, invariant, initial, modified, trials, *,
          changed_function=None, threshold=None, bounds=()):
    original = oracle.validate(compiled.original, initial.initial, initial.events)
    changed = oracle.validate(changed_function or compiled.original, modified.initial, modified.events)
    if (not initial.events or not modified.events
            or not _validated(original, len(initial.events)) or not _validated(changed, len(modified.events))
            or not _typed_distinct(original.trace[-1], changed.trace[-1])):
        return None
    atom = compiled.atom
    identity = stable_id("counterfactual", atom.identifier, family, initial.initial, initial.events,
                         modified.initial, modified.events,
                         (threshold.line, threshold.column, threshold.new_operator, threshold.new_value)
                         if threshold else None)
    return CounterfactualCase(identity, atom, family, requirement, invariant, initial, modified,
                              original, changed, bounds, trials, threshold)


def _one_step(compiled, state, event):
    return advance(compiled.atom, state, event, Hypothesis.RETAIN_STATE)


def _scenario_cases(compiled):
    atom = compiled.atom
    initial = atom.initial
    for index, event in enumerate(atom.alphabet, 1):
        first = _one_step(compiled, initial, event)
        repeated = _one_step(compiled, first, event) if first is not UNKNOWN else UNKNOWN
        if repeated is not UNKNOWN and _typed_distinct(first, repeated):
            case = _case(
                compiled, "duplicate_event", "Apply the same event a second time.",
                "Idempotence requires a repeated event to leave the final state unchanged.",
                Scenario(initial, (event,)), Scenario(initial, (event, event)), index,
                bounds=("Matched a singleton against exactly one repeat from the same starting state.",),
            )
            if case:
                yield case
                break

    for index, (left, right) in enumerate(islice(permutations(atom.alphabet, 2), _ORDER_TRIALS), 1):
        after_left = _one_step(compiled, initial, left)
        after_right = _one_step(compiled, initial, right)
        if after_left is UNKNOWN or after_right is UNKNOWN:
            continue
        left_right = _one_step(compiled, after_left, right)
        right_left = _one_step(compiled, after_right, left)
        if left_right is not UNKNOWN and right_left is not UNKNOWN and _typed_distinct(left_right, right_left):
            case = _case(
                compiled, "event_order", "Reverse the order of the two events.",
                "Order independence requires the same final state for both event orders.",
                Scenario(initial, (left, right)), Scenario(initial, (right, left)), index,
                bounds=("Compared two-event permutations from a common starting state.",),
            )
            if case:
                yield case
                break

    reached = {}
    for event in atom.alphabet:
        state = _one_step(compiled, initial, event)
        if state is not UNKNOWN and _typed_distinct(state, initial):
            reached[key(state)] = state
    for index, (state, event) in enumerate(
            islice(((state, event) for state in reached.values() for event in atom.alphabet), _ORDER_TRIALS), 1):
        normal = _one_step(compiled, initial, event)
        modified = _one_step(compiled, state, event)
        if normal is not UNKNOWN and modified is not UNKNOWN and _typed_distinct(normal, modified):
            case = _case(
                compiled, "initial_state", f"Start from `{state!r}` instead.",
                "Initial-state independence requires the same result from both starting states.",
                Scenario(initial, (event,)), Scenario(state, (event,)), index,
                bounds=("The alternate starting state is produced by a supported event. Compared one later event.",),
            )
            if case:
                yield case
                break


def _integer(node):
    if isinstance(node, ast.Constant) and type(node.value) is int:
        return node.value
    if (isinstance(node, ast.UnaryOp) and isinstance(node.op, (ast.USub, ast.UAdd))
            and isinstance(node.operand, ast.Constant) and type(node.operand.value) is int):
        return -node.operand.value if isinstance(node.op, ast.USub) else node.operand.value
    return None


def _thresholds(compiled):
    parameters = compiled.original.args.posonlyargs + compiled.original.args.args
    variable = parameters[1].arg
    for node in ast.walk(compiled.original):
        if (not isinstance(node, ast.Compare) or len(node.ops) != 1
                or not isinstance(node.left, ast.Name) or node.left.id != variable
                or type(node.ops[0]) not in _SYMBOL):
            continue
        value = _integer(node.comparators[0])
        if value is not None:
            yield node.lineno, node.col_offset, variable, _SYMBOL[type(node.ops[0])], value


def _edit(function, change, new_operator, new_value):
    if new_operator not in _OPERATORS or type(new_value) is not int or abs(new_value) > _MAX_INTEGER:
        return None
    body = deepcopy(function)
    for node in ast.walk(body):
        if (isinstance(node, ast.Compare) and node.lineno == change.line and node.col_offset == change.column
                and len(node.ops) == 1 and isinstance(node.left, ast.Name) and node.left.id == change.variable
                and _SYMBOL.get(type(node.ops[0])) == change.old_operator
                and _integer(node.comparators[0]) == change.old_value):
            node.ops = [_OPERATORS[new_operator]()]
            node.comparators = [ast.Constant(value=new_value)]
            return body
    return None


def _threshold_case(compiled):
    atom = compiled.atom
    if type(atom.alphabet[0]) is not int:
        return None
    params = compiled.original.args.posonlyargs + compiled.original.args.args
    for line, column, variable, comparison, threshold in _thresholds(compiled):
        for delta in (1, -1):
            proposed = ThresholdChange(line, column, variable, comparison, threshold,
                                       comparison, threshold + delta)
            changed = _edit(compiled.original, proposed, comparison, proposed.new_value)
            if changed is None:
                continue
            compiler = Compiler(*(arg.arg for arg in params))
            statements = changed.body[1:] if ast.get_docstring(changed, clean=False) is not None else changed.body
            alternative = replace(atom, program=compiler.block(statements))
            witness = shortest_distinguishing(
                atom.initial, atom.alphabet,
                lambda state, event: _one_step(compiled, state, event),
                lambda state, event: advance(alternative, state, event, Hypothesis.RETAIN_STATE),
                _LIMITS,
            )
            if witness.status != "found":
                continue
            scenario = Scenario(atom.initial, witness.events)
            case = _case(
                compiled, "threshold",
                f"On line {line}, replace `{variable} {comparison} {threshold}` with "
                f"`{variable} {comparison} {proposed.new_value}`.",
                "A substitute must produce the same observable states as the changed threshold requirement.",
                scenario, scenario, witness.evaluated_steps, changed_function=changed, threshold=proposed,
                bounds=("The threshold comparison uses the source-derived finite integer alphabet.",
                        "The first known difference is shortest within the bounded unit-event search."),
            )
            if (case and not _typed_distinct(case.alternative, witness.reference)
                    and not _typed_distinct(case.expected, witness.alternative)):
                return case
    return None


def counterfactual_scenarios(source: Source, revision: str, *, max_cases: int = 6) -> list[CounterfactualCase]:
    """Generate independently replayed examples of supported requirement changes."""
    if type(max_cases) is not int or not 1 <= max_cases <= 12:
        return []
    found = []
    for compiled in compile_transitions(source, revision):
        threshold = _threshold_case(compiled)
        if threshold:
            found.append(threshold)
        for case in _scenario_cases(compiled):
            if len(found) >= max_cases:
                break
            found.append(case)
        if len(found) >= max_cases:
            break
    return found[:max_cases]


def verify_threshold_proposal(case: CounterfactualCase, comparison: str, threshold: int) -> AdaptationCheck:
    """Check alternatives to a validated threshold requirement over the case alphabet."""
    change = case.threshold
    if case.family != "threshold" or not change:
        return AdaptationCheck("unsupported")
    compiled = next((item for item in compile_transitions(case.source, case.atom.revision)
                     if item.atom.identifier == case.atom_id), None)
    if compiled is None:
        return AdaptationCheck("unsupported")
    target = _edit(compiled.original, change, change.new_operator, change.new_value)
    proposal = _edit(compiled.original, change, comparison, threshold)
    if target is None or proposal is None:
        return AdaptationCheck("unsupported")

    unknown = False

    def follow(function, state, event):
        nonlocal unknown
        result = oracle.validate(function, state, (event,))
        if not _validated(result, 1):
            unknown = True
            return UNKNOWN
        return result.trace[0]

    result = shortest_distinguishing(
        case.atom.initial, case.atom.alphabet,
        lambda state, event: follow(target, state, event),
        lambda state, event: follow(proposal, state, event),
        _LIMITS,
    )
    if result.status == "found":
        scenario = Scenario(case.atom.initial, result.events)
        expected = oracle.validate(target, scenario.initial, scenario.events)
        attempted = oracle.validate(proposal, scenario.initial, scenario.events)
        if (_validated(expected, len(scenario.events)) and _validated(attempted, len(scenario.events))
                and _typed_distinct(expected.trace[-1], attempted.trace[-1])):
            return AdaptationCheck("counterexample", scenario, expected, attempted, result.evaluated_steps)
        return AdaptationCheck("unknown", work=result.evaluated_steps)
    if result.status == "no_witness_in_bounds" and not unknown:
        return AdaptationCheck("agrees_in_bounds", work=result.evaluated_steps)
    return AdaptationCheck("unknown", work=result.evaluated_steps)

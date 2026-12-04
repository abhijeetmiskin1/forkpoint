"""Generate shortest finite-state discrepancies and independently replay the source."""

from collections import deque
from dataclasses import dataclass
from typing import Callable, Iterable

from . import oracle
from .cache import ANALYSIS_CACHE
from .oracle import OracleResult
from .repository import Source
from .semantics import (
    UNKNOWN, BehaviorAtom, Hypothesis, Observation, Scalar, advance,
    compile_transitions, key, stable_id,
)


RESET_ON_FALLTHROUGH = Hypothesis.RESET_ON_FALLTHROUGH
INITIAL_STATE_GUARDS = Hypothesis.INITIAL_STATE_GUARDS
DEFAULT_ALTERNATIVES = (RESET_ON_FALLTHROUGH, INITIAL_STATE_GUARDS)
Step = Callable[[Scalar, Scalar], Observation]


@dataclass(frozen=True)
class SearchLimits:
    max_depth: int = 6
    max_pairs: int = 128
    max_steps: int = 4096

    def __post_init__(self):
        if (not 1 <= self.max_depth <= 8 or not 1 <= self.max_pairs <= 128
                or not 1 <= self.max_steps <= 4096):
            raise ValueError("search limits exceed the supported work budget")


@dataclass(frozen=True)
class SearchResult:
    status: str
    events: tuple[Scalar, ...] = ()
    reference: Observation = UNKNOWN
    alternative: Observation = UNKNOWN
    visited_pairs: int = 0
    evaluated_steps: int = 0


@dataclass(frozen=True)
class Scenario:
    initial: Scalar
    events: tuple[Scalar, ...]

    @property
    def render_events(self):
        return ", ".join(repr(event) for event in self.events)


@dataclass(frozen=True)
class StatefulWitness:
    identifier: str
    atom: BehaviorAtom
    hypothesis: Hypothesis
    scenario: Scenario
    oracle: OracleResult
    isolated_oracle: OracleResult
    alternative_trace: tuple[Scalar, ...]
    search: SearchResult
    limits: SearchLimits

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
    def atom_id(self):
        return self.atom.identifier

    @property
    def function(self):
        return self.atom.function

    @property
    def events(self):
        return self.scenario.events

    @property
    def initial(self):
        return self.scenario.initial

    @property
    def expected(self):
        return self.oracle.trace[-1]

    @property
    def alternative(self):
        return self.alternative_trace[-1]

    @property
    def reference_trace(self):
        return self.oracle.trace

    @property
    def isolated_expected(self):
        return self.isolated_oracle.trace[-1]

    @property
    def assumptions(self):
        return (
            "The function body is replayed with Python scalar values.",
            "Use the literal initial state and pass each return value as the next state.",
            "Module initialization, aliases and callers are outside this replay.",
            "The sequence is shortest over the declared finite event alphabet within the search bounds.",
        )

    @property
    def reference_model(self):
        return Hypothesis.RETAIN_STATE.value

    @property
    def alternative_model(self):
        return self.hypothesis.value

    def question(self, project):
        return (
            f"In {project}, replay the body of `{self.function}` in `{self.source.path}` from state "
            f"`{self.initial!r}` and process the input sequence `{self.scenario.render_events}` in order. "
            "Pass each returned state into the next call. What is the final state?"
        )


def shortest_distinguishing(
    initial: Scalar, alphabet: tuple[Scalar, ...], reference: Step, alternative: Step,
    limits: SearchLimits = SearchLimits(),
) -> SearchResult:
    """Find the shortest known distinction with bounded breadth-first traversal."""
    unfinished = deque([(initial, initial, ())])
    seen = {(key(initial), key(initial))}
    steps = 0
    while unfinished:
        left_state, right_state, prefix = unfinished.popleft()
        for event in alphabet:
            if steps >= limits.max_steps:
                return SearchResult("budget", visited_pairs=len(seen), evaluated_steps=steps)
            steps += 1
            left = reference(left_state, event)
            right = alternative(right_state, event)
            if left is UNKNOWN or right is UNKNOWN:
                continue
            path = (*prefix, event)
            if key(left) != key(right):
                return SearchResult("found", path, left, right, len(seen), steps)
            if len(path) >= limits.max_depth:
                continue
            pair = (key(left), key(right))
            if pair not in seen:
                if len(seen) >= limits.max_pairs:
                    return SearchResult("budget", visited_pairs=len(seen), evaluated_steps=steps)
                seen.add(pair)
                unfinished.append((left, right, path))
    return SearchResult("no_witness_in_bounds", visited_pairs=len(seen), evaluated_steps=steps)


def _trace(step: Step, scenario: Scenario) -> tuple[Scalar, ...] | None:
    state = scenario.initial
    trace = []
    for event in scenario.events:
        state = step(state, event)
        if state is UNKNOWN:
            return None
        trace.append(state)
    return tuple(trace)


def stateful_witnesses(
    source: Source, revision: str, *,
    alternatives: Iterable[Hypothesis] = DEFAULT_ALTERNATIVES,
    limits: SearchLimits = SearchLimits(),
) -> list[StatefulWitness]:
    """Search eligible alternatives; a caller may restrict them using answer evidence."""
    requested = tuple(dict.fromkeys(alternatives))
    cache_key = ANALYSIS_CACHE.key(
        "stateful", source.repo, source.path, revision, source.text,
        tuple(item.name for item in requested), limits.max_depth, limits.max_pairs, limits.max_steps,
        id(oracle.validate),
    )
    return list(ANALYSIS_CACHE.get_or_compute(
        cache_key, lambda: _compute_stateful_witnesses(source, revision, requested, limits),
    ))


def _compute_stateful_witnesses(
    source: Source, revision: str, requested: tuple[Hypothesis, ...], limits: SearchLimits,
) -> list[StatefulWitness]:
    found = []
    for compiled in compile_transitions(source, revision):
        atom = compiled.atom
        for hypothesis in requested:
            if hypothesis not in atom.hypotheses:
                continue

            def implementation(state, event):
                return advance(atom, state, event, Hypothesis.RETAIN_STATE)

            def rival(state, event):
                return advance(atom, state, event, hypothesis)

            result = shortest_distinguishing(atom.initial, atom.alphabet, implementation, rival, limits)
            if result.status != "found":
                continue
            scenario = Scenario(atom.initial, result.events)
            reference = oracle.validate(compiled.original, scenario.initial, scenario.events)
            isolated = oracle.validate(compiled.original, scenario.initial, scenario.events[-1:])
            compiled_trace = _trace(implementation, scenario)
            alternative_trace = _trace(rival, scenario)
            if (reference.status != "validated" or isolated.status != "validated"
                    or len(isolated.trace) != 1 or compiled_trace is None or alternative_trace is None
                    or tuple(map(key, reference.trace)) != tuple(map(key, compiled_trace))
                    or key(reference.trace[-1]) == key(alternative_trace[-1])):
                continue
            identity = stable_id("witness", atom.identifier, hypothesis.name, scenario.initial, scenario.events)
            found.append(StatefulWitness(
                identity, atom, hypothesis, scenario, reference, isolated, alternative_trace, result, limits,
            ))
    return found

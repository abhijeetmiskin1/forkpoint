"""Search for repeated-event violations in supported finite transition models."""

import argparse
from collections import deque
from dataclasses import asdict, dataclass
import json
from pathlib import Path

from .cache import ANALYSIS_CACHE
from .oracle import validate
from .repository import Source, snapshot
from .semantics import Hypothesis, Scalar, UNKNOWN, advance, compile_transitions, key


MAX_PREFIX = 3
MAX_CHECKS = 256


@dataclass(frozen=True)
class IdempotenceFinding:
    function: str
    status: str
    revision: str
    evidence: tuple[dict, ...]
    alphabet: tuple[Scalar, ...]
    checks: int
    events: tuple[Scalar, ...] = ()
    trace: tuple[Scalar, ...] = ()


def _idempotence(compiled):
    atom = compiled.atom

    def finding(status, checks, events=(), trace=()):
        return IdempotenceFinding(atom.function, status, atom.revision, atom.evidence,
                                  atom.alphabet, checks, events, trace)

    if atom.event_domain_span is None:
        return finding("unsupported_domain", 0)

    pending = deque([(atom.initial, ())])
    visited = {key(atom.initial)}
    checks = 0
    while pending:
        state, prefix = pending.popleft()
        for event in atom.alphabet:
            if checks >= MAX_CHECKS:
                return finding("search_limit", checks)
            checks += 1
            first = advance(atom, state, event, Hypothesis.RETAIN_STATE)
            if first is UNKNOWN:
                return finding("unsupported_transition", checks)
            second = advance(atom, first, event, Hypothesis.RETAIN_STATE)
            events = (*prefix, event, event)
            observed = validate(compiled.original, atom.initial, events)
            if (second is UNKNOWN or observed.status != "validated"
                    or len(observed.trace) != len(events)
                    or tuple(map(key, observed.trace[-2:])) != (key(first), key(second))):
                return finding("unsupported_transition", checks)
            if key(first) != key(second):
                return finding("counterexample", checks, events, observed.trace)
            if len(prefix) < MAX_PREFIX and key(first) not in visited:
                visited.add(key(first))
                pending.append((first, (*prefix, event)))
    return finding("observed_within_bounds", checks)


def transition_idempotence(source: Source, revision: str) -> tuple[IdempotenceFinding, ...]:
    """Check duplicate events after prefixes up to three steps in the declared domain."""
    cache_key = ANALYSIS_CACHE.key("idempotence", source.repo, source.path, revision, source.text, id(validate))
    return ANALYSIS_CACHE.get_or_compute(
        cache_key, lambda: tuple(_idempotence(compiled) for compiled in compile_transitions(source, revision)),
    )


@dataclass(frozen=True)
class CommutativityFinding:
    function: str
    status: str
    revision: str
    evidence: tuple[dict, ...]
    alphabet: tuple[Scalar, ...]
    checks: int
    order_ab: tuple[Scalar, ...] = ()
    order_ba: tuple[Scalar, ...] = ()
    trace_ab: tuple[Scalar, ...] = ()
    trace_ba: tuple[Scalar, ...] = ()


@dataclass(frozen=True)
class ReachabilityFinding:
    function: str
    status: str
    revision: str
    evidence: tuple[dict, ...]
    initial: Scalar
    reachable_states: tuple[Scalar, ...] = ()
    unreachable_declared_states: tuple[Scalar, ...] = ()
    explored_transitions: int = 0


def _declared_literal_returns(instructions) -> list[Scalar]:
    from .semantics import Branch, Field, Return

    found = []
    for inst in instructions:
        if isinstance(inst, Return):
            if inst.value is not Field.STATE:
                found.append(inst.value)
        elif isinstance(inst, Branch):
            found.extend(_declared_literal_returns(inst.body))
            found.extend(_declared_literal_returns(inst.otherwise))
    return found


def _commutativity(compiled) -> CommutativityFinding:
    atom = compiled.atom

    def finding(status, checks, ab=(), ba=(), tab=(), tba=()):
        return CommutativityFinding(atom.function, status, atom.revision, atom.evidence,
                                    atom.alphabet, checks, ab, ba, tab, tba)

    if atom.event_domain_span is None:
        return finding("unsupported_domain", 0)
    checks = 0
    for idx, left in enumerate(atom.alphabet):
        for right in atom.alphabet[idx + 1:]:
            if checks >= MAX_CHECKS:
                return finding("search_limit", checks)
            checks += 1
            ab = (left, right)
            ba = (right, left)
            obs_ab = validate(compiled.original, atom.initial, ab)
            obs_ba = validate(compiled.original, atom.initial, ba)
            if (obs_ab.status != "validated" or obs_ba.status != "validated"
                    or len(obs_ab.trace) != 2 or len(obs_ba.trace) != 2):
                return finding("unsupported_transition", checks)
            if key(obs_ab.trace[-1]) != key(obs_ba.trace[-1]):
                return finding("counterexample", checks, ab, ba, obs_ab.trace, obs_ba.trace)
    return finding("observed_within_bounds", checks)


def _reachability(compiled) -> ReachabilityFinding:
    atom = compiled.atom
    declared = {key(atom.initial): atom.initial}
    for val in _declared_literal_returns(atom.program):
        declared.setdefault(key(val), val)
    pending = deque([(atom.initial, ())])
    visited = {key(atom.initial): atom.initial}
    transitions = 0
    while pending:
        state, prefix = pending.popleft()
        if len(prefix) >= MAX_PREFIX + 1:
            continue
        for event in atom.alphabet:
            if transitions >= MAX_CHECKS:
                return ReachabilityFinding(
                    atom.function, "search_limit", atom.revision, atom.evidence, atom.initial,
                    tuple(visited.values()),
                    tuple(val for k, val in declared.items() if k not in visited),
                    transitions,
                )
            transitions += 1
            nxt = advance(atom, state, event, Hypothesis.RETAIN_STATE)
            if nxt is UNKNOWN:
                continue
            obs = validate(compiled.original, atom.initial, (*prefix, event))
            if obs.status != "validated" or len(obs.trace) != len(prefix) + 1 or key(obs.trace[-1]) != key(nxt):
                continue
            k = key(nxt)
            if k not in visited:
                visited[k] = nxt
                pending.append((nxt, (*prefix, event)))
    unreachable = tuple(val for k, val in declared.items() if k not in visited)
    status = "dead_states_detected" if unreachable else "all_declared_reachable"
    return ReachabilityFinding(
        atom.function, status, atom.revision, atom.evidence, atom.initial,
        tuple(visited.values()), unreachable, transitions,
    )


def transition_commutativity(source: Source, revision: str) -> tuple[CommutativityFinding, ...]:
    """Check order-independence f(f(s, a), b) == f(f(s, b), a) across declared events."""
    cache_key = ANALYSIS_CACHE.key("commutativity", source.repo, source.path, revision, source.text, id(validate))
    return ANALYSIS_CACHE.get_or_compute(
        cache_key, lambda: tuple(_commutativity(compiled) for compiled in compile_transitions(source, revision)),
    )


def transition_reachability(source: Source, revision: str) -> tuple[ReachabilityFinding, ...]:
    """Find reachable vs. dead/unreachable declared literal states within bounded BFS."""
    cache_key = ANALYSIS_CACHE.key("reachability", source.repo, source.path, revision, source.text, id(validate))
    return ANALYSIS_CACHE.get_or_compute(
        cache_key, lambda: tuple(_reachability(compiled) for compiled in compile_transitions(source, revision)),
    )


def main():
    from . import __version__

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--version", action="version", version=f"forkpoint {__version__}")
    parser.add_argument("repository", type=Path)
    parser.add_argument("source_path")
    parser.add_argument("--authorized-root", type=Path, required=True)
    args = parser.parse_args()
    repo = args.repository.absolute()
    committed = snapshot({"path": str(repo), "name": repo.name},
                         authorized_root=args.authorized_root.absolute())
    selected = next((source for source in committed.sources if source.path == args.source_path), None)
    revision = committed.head["commit"] if committed.head else None
    findings = transition_idempotence(selected, revision) if selected and revision else ()
    print(json.dumps({"revision": revision, "path": args.source_path,
                      "max_prefix": MAX_PREFIX, "max_checks_per_function": MAX_CHECKS,
                      "status": "analyzed" if findings else "unsupported",
                      "findings": [asdict(item) for item in findings]}, indent=2, allow_nan=False))


if __name__ == "__main__":
    main()

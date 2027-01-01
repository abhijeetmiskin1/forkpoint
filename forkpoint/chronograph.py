"""Compare a supported Python transition in committed main and its first parent."""

import argparse
from dataclasses import asdict, dataclass, replace
import json
from pathlib import Path
import time

from . import oracle
from .cache import ANALYSIS_CACHE
from .repository import first_parent_sources
from .semantics import MAX_EVENT_VALUES, UNKNOWN, Hypothesis, Scalar, advance, compile_transitions, key
from .stateful import SearchLimits, shortest_distinguishing


HISTORY_LIMITS = SearchLimits(max_depth=4, max_pairs=64, max_steps=1024)
HISTORY_SECONDS = 15


@dataclass(frozen=True)
class HistoricalLocation:
    repo: str
    revision: str
    path: str
    spans: tuple[tuple[int, int], ...]


@dataclass(frozen=True)
class HistoricalFinding:
    function: str
    status: str
    reason: str
    previous: HistoricalLocation | None = None
    current: HistoricalLocation | None = None
    initial: Scalar = None
    alphabet: tuple[Scalar, ...] = ()
    domain: str = ""
    events: tuple[Scalar, ...] = ()
    previous_trace: tuple[Scalar, ...] = ()
    current_trace: tuple[Scalar, ...] = ()
    visited_pairs: int = 0
    evaluated_steps: int = 0
    oracle_method: str | None = None


@dataclass(frozen=True)
class HistoryAnalysis:
    status: str
    reason: str
    path: str
    limits: SearchLimits
    previous_revision: str | None = None
    current_revision: str | None = None
    findings: tuple[HistoricalFinding, ...] = ()


def _location(compiled):
    atom = compiled.atom
    return HistoricalLocation(atom.source.repo, atom.revision, atom.source.path,
                              tuple((ref["start_line"], ref["end_line"]) for ref in atom.evidence))


def _common_domain(previous, current):
    old, new = previous.atom, current.atom
    if key(old.initial) != key(new.initial) or type(old.alphabet[0]) is not type(new.alphabet[0]):
        return (), ""
    if old.event_domain_span and new.event_domain_span:
        new_events = {key(event) for event in new.alphabet}
        alphabet = tuple(event for event in old.alphabet if key(event) in new_events)
        return alphabet, "Intersection of the two declared event alphabets"
    if old.event_domain_span:
        return old.alphabet, "Previous revision's declared alphabet with the same event type"
    if new.event_domain_span:
        return new.alphabet, "Current revision's declared alphabet with the same event type"
    union = {key(event): event for event in (*old.alphabet, *new.alphabet)}
    if len(union) > MAX_EVENT_VALUES:
        return (), ""
    return tuple(union[item] for item in sorted(union)), "Union of inferred finite representatives"


class _VerifiedMachine:
    def __init__(self, compiled, alphabet, deadline):
        self.compiled = compiled
        self.model = replace(compiled.atom, alphabet=alphabet)
        self.deadline = deadline
        self.cache = {}
        self.incomplete = False
        self.timed_out = False

    def __call__(self, state, event):
        if time.monotonic() >= self.deadline:
            self.timed_out = True
            return UNKNOWN
        identity = key(state), key(event)
        if identity in self.cache:
            return self.cache[identity]
        modeled = advance(self.model, state, event, Hypothesis.RETAIN_STATE)
        direct = oracle.validate(self.compiled.original, state, (event,))
        if (modeled is UNKNOWN or direct.status != "validated" or len(direct.trace) != 1
                or key(modeled) != key(direct.trace[0])):
            self.incomplete = True
            modeled = UNKNOWN
        self.cache[identity] = modeled
        return modeled


def compare_transitions(previous, current, limits, deadline):
    """Compare two compiled transitions through the independent replay gate."""
    alphabet, domain = _common_domain(previous, current)
    fields = {"function": previous.atom.function, "previous": _location(previous),
              "current": _location(current)}
    if not alphabet:
        return HistoricalFinding(status="unsupported", reason="The versions lack a common bounded domain.", **fields)
    initial = previous.atom.initial
    old = _VerifiedMachine(previous, alphabet, deadline)
    new = _VerifiedMachine(current, alphabet, deadline)
    search = shortest_distinguishing(initial, alphabet, old, new, limits)
    fields.update(initial=initial, alphabet=alphabet, domain=domain, visited_pairs=search.visited_pairs,
                  evaluated_steps=search.evaluated_steps)
    if search.status == "budget" or old.timed_out or new.timed_out:
        return HistoricalFinding(status="budget_exhausted", reason="The bounded comparison reached its limit.", **fields)
    if old.incomplete or new.incomplete:
        return HistoricalFinding(status="unknown", reason="The independent replay could not verify a modeled step.",
                                 **fields)
    if search.status != "found":
        return HistoricalFinding(
            status="equivalent_in_bounds", reason="All explored traces agreed inside the reported alphabet and depth.",
            oracle_method="restricted_python_source_replay", **fields,
        )
    before = oracle.validate(previous.original, initial, search.events)
    after = oracle.validate(current.original, initial, search.events)
    if (before.status != "validated" or after.status != "validated"
            or len(before.trace) != len(search.events) or len(after.trace) != len(search.events)
            or key(before.trace[-1]) != key(search.reference) or key(after.trace[-1]) != key(search.alternative)):
        return HistoricalFinding(status="unknown", reason="The independent replay could not confirm the sequence.",
                                 **fields)
    return HistoricalFinding(
        status="changed", reason="This is the shortest validated difference within the reported alphabet and depth.",
        events=search.events, previous_trace=before.trace, current_trace=after.trace,
        oracle_method=before.method, **fields,
    )


def analyze_history(repo, path, *, authorized_root, function=None, limits=HISTORY_LIMITS,
                    preloaded_revisions=None):
    """Check the same path and defined function in the two committed revisions."""
    if not isinstance(path, str) or not path.endswith(".py"):
        return HistoryAnalysis("unsupported", "This comparison supports Python transition sources.", str(path), limits)
    deadline = time.monotonic() + HISTORY_SECONDS
    revisions = preloaded_revisions if preloaded_revisions is not None else first_parent_sources(
        repo, path, authorized_root=authorized_root, deadline=deadline,
    )
    if revisions is None:
        return HistoryAnalysis("unsupported", "Authorized main and first-parent commits were unavailable.", path, limits)
    common = {"path": path, "limits": limits, "previous_revision": revisions.previous_revision,
              "current_revision": revisions.current_revision}
    if revisions.previous is None or revisions.current is None:
        return HistoryAnalysis(status="unsupported", reason="Readable regular source is required in both revisions.",
                               **common)
    cache_key = ANALYSIS_CACHE.key(
        "chronograph_history", revisions.current.repo, path,
        f"{revisions.previous_revision}:{revisions.current_revision}",
        revisions.previous.text + "\0" + revisions.current.text,
        function, limits.max_depth, limits.max_pairs, limits.max_steps,
    )

    def _compute():
        old = {item.atom.function: item for item in compile_transitions(revisions.previous, revisions.previous_revision)}
        new = {item.atom.function: item for item in compile_transitions(revisions.current, revisions.current_revision)}
        names = (function,) if function is not None else sorted(old.keys() | new.keys())
        if not names:
            return ()
        out = []
        for name in names:
            if name in old and name in new:
                out.append(compare_transitions(old[name], new[name], limits, deadline))
            else:
                out.append(HistoricalFinding(
                    name, "unsupported", "The named transition must be supported in both revisions.",
                    _location(old[name]) if name in old else None, _location(new[name]) if name in new else None,
                ))
        return tuple(out)

    findings = ANALYSIS_CACHE.get_or_compute(cache_key, _compute)
    if not findings:
        return HistoryAnalysis(status="unsupported", reason="No supported transition was found in either revision.",
                               **common)
    return HistoryAnalysis(status="analyzed", reason="Findings apply to the reported domains and revisions.",
                           findings=findings, **common)


def main():
    from . import __version__

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--version", action="version", version=f"forkpoint {__version__}")
    parser.add_argument("repository", type=Path)
    parser.add_argument("source_path", help="repository-relative committed Python file")
    parser.add_argument("--authorized-root", type=Path, required=True)
    parser.add_argument("--function", help="compare only a named transition")
    args = parser.parse_args()
    repository = args.repository.absolute()
    result = analyze_history({"name": repository.name, "path": str(repository)}, args.source_path,
                             authorized_root=args.authorized_root.absolute(), function=args.function)
    print(json.dumps(asdict(result), indent=2, ensure_ascii=False, allow_nan=False))


if __name__ == "__main__":
    main()

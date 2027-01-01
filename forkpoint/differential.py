"""Compare selected Python transitions in two authorized committed implementations."""

import argparse
from dataclasses import asdict, dataclass
import json
from pathlib import Path, PurePosixPath
import time

from .chronograph import (
    HISTORY_LIMITS, HISTORY_SECONDS, HistoricalFinding, compare_transitions,
)
from .repository import snapshot
from .semantics import compile_transitions
from .stateful import SearchLimits


@dataclass(frozen=True)
class DifferentialAnalysis:
    status: str
    reason: str
    left_revision: str | None
    right_revision: str | None
    limits: SearchLimits
    finding: HistoricalFinding | None = None


def _valid_selection(path, function):
    if not isinstance(path, str) or not path.endswith(".py") or not path.isprintable():
        return False
    location = PurePosixPath(path)
    return (not location.is_absolute() and ".." not in location.parts
            and location.as_posix() == path
            and isinstance(function, str) and function.isidentifier())


def _selected_transition(committed, path, function):
    if committed.head is None:
        return None
    source = next((source for source in committed.sources if source.path == path), None)
    if source is None:
        return None
    return next((item for item in compile_transitions(source, committed.head["commit"])
                 if item.atom.function == function), None)


def compare_implementations(left_repo, left_path, left_function, right_repo, right_path,
                            right_function, *, authorized_root, limits=HISTORY_LIMITS):
    """Check an explicitly selected pair from Git main, with no guessed pairing."""
    if not (_valid_selection(left_path, left_function) and _valid_selection(right_path, right_function)):
        return DifferentialAnalysis("unsupported", "Select a literal Python path and function on each side.",
                                    None, None, limits)
    deadline = time.monotonic() + HISTORY_SECONDS
    left = snapshot(left_repo, authorized_root=authorized_root, deadline=deadline)
    right = snapshot(right_repo, authorized_root=authorized_root, deadline=deadline)
    older = _selected_transition(left, left_path, left_function)
    newer = _selected_transition(right, right_path, right_function)
    left_revision = left.head["commit"] if left.head else None
    right_revision = right.head["commit"] if right.head else None
    if time.monotonic() >= deadline:
        return DifferentialAnalysis("budget_exhausted", "The committed source scan reached its time limit.",
                                    left_revision, right_revision, limits)
    if older is None or newer is None:
        return DifferentialAnalysis(
            "unsupported", "Both selected functions require readable, supported committed sources.",
            left_revision, right_revision, limits,
        )
    if older.atom.event_domain_span is None or newer.atom.event_domain_span is None:
        return DifferentialAnalysis(
            "unsupported", "Two implementation comparisons require explicitly declared event alphabets.",
            left_revision, right_revision, limits,
        )
    result = compare_transitions(older, newer, limits, deadline)
    return DifferentialAnalysis(result.status, result.reason, left_revision, right_revision, limits, result)


def main():
    from . import __version__

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--version", action="version", version=f"forkpoint {__version__}")
    for side in ("left", "right"):
        parser.add_argument(f"{side}_repository", type=Path)
        parser.add_argument(f"{side}_source")
        parser.add_argument(f"{side}_function")
    parser.add_argument("--authorized-root", type=Path, required=True)
    args = parser.parse_args()
    left = args.left_repository.absolute()
    right = args.right_repository.absolute()
    result = compare_implementations(
        {"name": left.name, "path": str(left)}, args.left_source, args.left_function,
        {"name": right.name, "path": str(right)}, args.right_source, args.right_function,
        authorized_root=args.authorized_root.absolute(),
    )
    print(json.dumps(asdict(result), indent=2, ensure_ascii=False, allow_nan=False))


if __name__ == "__main__":
    main()

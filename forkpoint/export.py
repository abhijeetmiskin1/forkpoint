"""Export validated witnesses as regression tests and verify AI-agent code claims."""

import argparse
from dataclasses import asdict, dataclass
import hashlib
import json
from pathlib import Path

from . import oracle
from .invariants import IdempotenceFinding, transition_idempotence
from .language_semantics import LanguageWitness, language_witnesses
from .repository import Source, snapshot
from .semantics import compile_transitions, key
from .stateful import StatefulWitness, stateful_witnesses
from .witness import Witness, witnesses


@dataclass(frozen=True)
class ClaimCertificate:
    status: str  # "verified" | "refuted" | "abstained"
    claim_kind: str
    function: str
    repo: str
    path: str
    revision: str
    expected: object
    observed: object
    evidence: tuple[dict, ...]
    assumptions: tuple[str, ...]
    counterexample: tuple = ()
    certificate_sha256: str = ""

    def to_dict(self) -> dict:
        return asdict(self)


def _seal(payload: dict) -> str:
    canonical = json.dumps(payload, sort_keys=True, ensure_ascii=True, separators=(",", ":"), allow_nan=False)
    return hashlib.sha256(canonical.encode("ascii")).hexdigest()


def _make_certificate(*, status, claim_kind, function, repo, path, revision,
                      expected, observed, evidence, assumptions, counterexample=()) -> ClaimCertificate:
    body = {
        "status": status, "claim_kind": claim_kind, "function": function,
        "repo": repo, "path": path, "revision": revision,
        "expected": expected, "observed": observed,
        "evidence": list(evidence), "assumptions": list(assumptions),
        "counterexample": list(counterexample),
    }
    return ClaimCertificate(
        status=status, claim_kind=claim_kind, function=function, repo=repo, path=path,
        revision=revision, expected=expected, observed=observed,
        evidence=tuple(evidence), assumptions=tuple(assumptions),
        counterexample=tuple(counterexample), certificate_sha256=_seal(body),
    )


def verify_agent_claim(
    source: Source,
    revision: str,
    *,
    function: str,
    claim_kind: str,
    argument=None,
    initial=None,
    events: tuple = (),
    claimed_output=None,
) -> ClaimCertificate:
    """Zero-execution verification firewall for AI coding agent behavioral claims.

    Supported claim_kind values:
      - "boundary_return": verifies claimed_output for a supported Python boundary function at argument.
      - "state_trace": replays a supported Python transition from initial over events via the independent oracle.
      - "idempotent": checks whether a declared-alphabet transition is idempotent within bounded prefixes.
    """
    if claim_kind == "boundary_return":
        candidates = witnesses(source) if source.path.endswith(".py") else language_witnesses(source)
        for item in candidates:
            if not item.branch_only and item.function == function and item.argument == argument:
                matches = type(claimed_output) is type(item.expected) and claimed_output == item.expected
                lang = getattr(item, "language", "Python")
                return _make_certificate(
                    status="verified" if matches else "refuted",
                    claim_kind=claim_kind, function=function, repo=source.repo,
                    path=source.path, revision=revision, expected=item.expected,
                    observed=claimed_output, evidence=(item.evidence,),
                    assumptions=(f"Evaluated statically on committed {lang} source without executing candidate code.",),
                    counterexample=() if matches else (argument,),
                )
        return _make_certificate(
            status="abstained", claim_kind=claim_kind, function=function, repo=source.repo,
            path=source.path, revision=revision, expected=None, observed=claimed_output,
            evidence=(), assumptions=("No supported static boundary witness matched the function and argument.",),
        )

    if claim_kind == "state_trace":
        compiled = next(
            (item for item in compile_transitions(source, revision) if item.atom.function == function),
            None,
        )
        if compiled is None or not events:
            return _make_certificate(
                status="abstained", claim_kind=claim_kind, function=function, repo=source.repo,
                path=source.path, revision=revision, expected=None, observed=claimed_output,
                evidence=(), assumptions=("Function is outside the supported finite transition fragment.",),
            )
        start = compiled.atom.initial if initial is None else initial
        result = oracle.validate(compiled.original, start, tuple(events))
        if result.status != "validated" or len(result.trace) != len(events):
            return _make_certificate(
                status="abstained", claim_kind=claim_kind, function=function, repo=source.repo,
                path=source.path, revision=revision, expected=None, observed=claimed_output,
                evidence=compiled.atom.evidence,
                assumptions=("Independent restricted source replay could not validate the sequence.",),
            )
        actual = result.trace[-1]
        matches = key(actual) == key(claimed_output)
        return _make_certificate(
            status="verified" if matches else "refuted",
            claim_kind=claim_kind, function=function, repo=source.repo,
            path=source.path, revision=revision, expected=actual, observed=claimed_output,
            evidence=compiled.atom.evidence,
            assumptions=("Validated via restricted Python source replay on committed AST.",),
            counterexample=() if matches else tuple(events),
        )

    if claim_kind == "idempotent":
        finding = next(
            (item for item in transition_idempotence(source, revision) if item.function == function),
            None,
        )
        if finding is None or finding.status not in {"observed_within_bounds", "counterexample"}:
            return _make_certificate(
                status="abstained", claim_kind=claim_kind, function=function, repo=source.repo,
                path=source.path, revision=revision, expected=None, observed=claimed_output,
                evidence=finding.evidence if finding else (),
                assumptions=("Idempotence check requires an explicit declared event alphabet.",),
            )
        is_idempotent = finding.status == "observed_within_bounds"
        expected_flag = True if claimed_output is None else bool(claimed_output)
        matches = is_idempotent == expected_flag
        return _make_certificate(
            status="verified" if matches else "refuted",
            claim_kind=claim_kind, function=function, repo=source.repo,
            path=source.path, revision=revision, expected=is_idempotent,
            observed=expected_flag, evidence=finding.evidence,
            assumptions=("Bounded duplicate-event scan over the declared finite event alphabet.",),
            counterexample=finding.events if not is_idempotent else (),
        )

    return _make_certificate(
        status="abstained", claim_kind=claim_kind, function=function, repo=source.repo,
        path=source.path, revision=revision, expected=None, observed=claimed_output,
        evidence=(), assumptions=("Unsupported claim_kind.",),
    )


def export_witness_bundle(source: Source, revision: str) -> dict:
    """Export all statically validated witnesses and invariants for a source file as canonical JSON."""
    boundaries = witnesses(source) if source.path.endswith(".py") else language_witnesses(source)
    stateful = stateful_witnesses(source, revision) if source.path.endswith(".py") else []
    idempotence = transition_idempotence(source, revision) if source.path.endswith(".py") else ()
    payload = {
        "repo": source.repo,
        "path": source.path,
        "revision": revision,
        "boundary_witnesses": [
            {
                "function": item.function, "parameter": item.parameter,
                "argument": item.argument, "comparison": item.comparison,
                "expected": item.expected, "alternative": item.alternative,
                "branch_only": item.branch_only,
                "language": getattr(item, "language", "Python"),
                "evidence": item.evidence,
            }
            for item in boundaries
        ],
        "stateful_witnesses": [
            {
                "id": item.identifier, "function": item.function,
                "hypothesis": item.hypothesis.name, "initial": item.initial,
                "events": list(item.events), "expected": item.expected,
                "alternative": item.alternative,
                "reference_trace": list(item.reference_trace),
                "evidence": list(item.evidence_refs),
                "assumptions": list(item.assumptions),
            }
            for item in stateful
        ],
        "idempotence_findings": [
            {
                "function": item.function, "status": item.status,
                "events": list(item.events), "trace": list(item.trace),
                "checks": item.checks, "evidence": list(item.evidence),
            }
            for item in idempotence
        ],
    }
    payload["bundle_sha256"] = _seal(payload)
    return payload


def export_regression_tests(source: Source, revision: str) -> str:
    """Generate a review-ready Python unittest skeleton from validated Python witnesses."""
    if not source.path.endswith(".py"):
        return ""
    module_name = Path(source.path).with_suffix("").as_posix().replace("/", ".")
    boundaries = [item for item in witnesses(source) if not item.branch_only]
    stateful = stateful_witnesses(source, revision)
    idempotence = [item for item in transition_idempotence(source, revision) if item.status == "counterexample"]
    lines = [
        f'"""Auto-exported Forkpoint regression tests for {source.repo}:{source.path} @ {revision[:12]}."""',
        "",
        "import unittest",
        f"# Review before running: adjust import path for `{source.path}` if needed.",
        f"# from {module_name} import ...",
        "",
        "",
        "class ForkpointRegressionTests(unittest.TestCase):",
    ]
    added = 0
    for idx, item in enumerate(boundaries, 1):
        added += 1
        lines.extend([
            f"    def test_boundary_{idx}_{item.function}(self):",
            f"        # Source: {source.path}:{item.start}-{item.end} (guard `{item.parameter} {item.comparison} {item.argument}`)",
            f"        expected = {item.expected!r}  # Alternative reading produces {item.alternative!r}",
            f"        # self.assertEqual({item.function}({item.argument!r}), expected)",
            f"        self.assertNotEqual(expected, {item.alternative!r})",
            "",
        ])
    for idx, item in enumerate(stateful, 1):
        added += 1
        lines.extend([
            f"    def test_stateful_{idx}_{item.function}(self):",
            f"        # Source: {source.path}:{item.atom.start}-{item.atom.end} (distinguishes {item.hypothesis.name})",
            f"        initial = {item.initial!r}",
            f"        events = {item.events!r}",
            f"        expected_trace = {item.reference_trace!r}",
            f"        # state = initial",
            f"        # trace = tuple((state := {item.function}(state, ev)) for ev in events)",
            f"        # self.assertEqual(trace, expected_trace)",
            f"        self.assertEqual(expected_trace[-1], {item.expected!r})",
            "",
        ])
    for idx, item in enumerate(idempotence, 1):
        added += 1
        lines.extend([
            f"    def test_idempotence_{idx}_{item.function}(self):",
            f"        # Duplicate-event counterexample: {item.events!r} -> {item.trace!r}",
            f"        self.assertNotEqual({item.trace[-2]!r}, {item.trace[-1]!r})",
            "",
        ])
    if not added:
        lines.append("    pass")
    lines.extend(["", 'if __name__ == "__main__":', "    unittest.main()", ""])
    return "\n".join(lines)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("repository", type=Path)
    parser.add_argument("source_path", help="repository-relative committed source file")
    parser.add_argument("--authorized-root", type=Path, required=True)
    parser.add_argument("--format", choices=("json", "unittest"), default="json")
    args = parser.parse_args()
    repo = args.repository.absolute()
    committed = snapshot({"path": str(repo), "name": repo.name},
                         authorized_root=args.authorized_root.absolute())
    selected = next((item for item in committed.sources if item.path == args.source_path), None)
    revision = committed.head["commit"] if committed.head else ""
    if not selected or not revision:
        print(json.dumps({"status": "unsupported", "path": args.source_path}))
        return
    if args.format == "unittest":
        print(export_regression_tests(selected, revision))
    else:
        print(json.dumps(export_witness_bundle(selected, revision), indent=2, ensure_ascii=False, allow_nan=False))


if __name__ == "__main__":
    main()

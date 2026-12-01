"""Audit generated witnesses against independent transition tables."""
import argparse
from collections import Counter
from hashlib import sha256
from itertools import product
import json
from pathlib import Path
import platform
from statistics import median
from time import perf_counter

from forkpoint.repository import Source

from .stateful_cases import DEVELOPMENT, HOLDOUT, UNSUPPORTED_SOURCE


FIXED_DEPTH = 2


def trace(transition, initial, events):
    observations = []
    for event in events:
        initial = transition(initial, event)
        observations.append(initial)
    return tuple(observations)


def labeled_outcomes(case, events):
    actual = trace(case.reference, case.initial, events)
    alternative = trace(case.alternative, case.initial, events)
    return actual, alternative


def fixed_bank(case):
    """Find a single prevalidated scenario from a fixed depth-two bank per pair."""
    for depth in range(1, FIXED_DEPTH + 1):
        for events in product(case.alphabet, repeat=depth):
            actual, alternative = labeled_outcomes(case, events)
            if actual[-1] != alternative[-1]:
                return events, actual, alternative
    return None


def same_value(left, right):
    return type(left) is type(right) and left == right


def audit_witness(case, witness, smallest):
    events = tuple(witness.events)
    if not events:
        raise AssertionError("validated witness contains no events")
    actual, alternative = labeled_outcomes(case, events)
    evidence = witness.evidence
    lines = case.source.splitlines()
    valid_span = (evidence["type"] == "code" and evidence["repo"] == case.name
                  and evidence["path"] == f"{case.name}.py"
                  and 1 <= evidence["start_line"] <= evidence["end_line"] <= len(lines))
    return {
        "events": events, "expected": witness.expected, "alternative": witness.alternative,
        "independent_reference_trace": actual, "independent_alternative_trace": alternative,
        "source_reference": evidence, "valid_source_span": valid_span,
        "assumptions": witness.assumptions,
        "search_steps": witness.search.evaluated_steps,
        "oracle_method": witness.oracle.method,
        "agrees_with_independent_labels": (
            same_value(witness.initial, case.initial) and same_value(witness.expected, actual[-1])
            and same_value(witness.alternative, alternative[-1]) and actual[-1] != alternative[-1]
            and witness.oracle.status == "validated"
            and tuple(witness.reference_trace) == actual and tuple(witness.alternative_trace) == alternative
        ),
        "shortest_in_independently_labeled_domain": len(events) == smallest,
    }


def run_case(case, compile_witnesses, repeats):
    bank = fixed_bank(case)
    if bank is None or len(bank[0]) != case.expected_length:
        raise AssertionError(f"{case.name} does not have the independently specified shortest length")
    source = Source(case.name, f"{case.name}.py", case.source)
    revision = sha256(case.source.encode("utf-8")).hexdigest()
    durations = []
    signatures = Counter()
    evidence = []
    for iteration in range(repeats):
        start = perf_counter()
        witnesses = compile_witnesses(source, revision)
        durations.append(perf_counter() - start)
        run_evidence = [audit_witness(case, witness, len(bank[0])) for witness in witnesses]
        signatures[json.dumps(run_evidence, sort_keys=True)] += 1
        if iteration == 0:
            evidence = run_evidence

    successful = [item for item in evidence if item["agrees_with_independent_labels"]
                  and item["shortest_in_independently_labeled_domain"] and item["valid_source_span"]]
    return {
        "repository_family": case.name,
        "partition": case.partition,
        "source_sha256": revision,
        "event_alphabet": case.alphabet,
        "reference_state_model": "hand-authored transition table",
        "adw": {
            "validated_witnesses": evidence, "audited_witnesses": len(evidence),
            "witnesses_passing_audit": len(successful), "stable_over_repeats": len(signatures) == 1,
            "compile_and_search_p50_seconds": median(durations),
            "compile_and_search_max_seconds": max(durations),
        },
        "fixed_bank": {"events": bank[0], "reference_trace": bank[1], "alternative_trace": bank[2]},
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path)
    parser.add_argument("--repeats", type=int, default=25)
    args = parser.parse_args()
    if not 1 <= args.repeats <= 1000:
        parser.error("--repeats must be from 1 to 1000")

    from forkpoint.stateful import stateful_witnesses

    cases = [run_case(case, stateful_witnesses, args.repeats) for case in (DEVELOPMENT, HOLDOUT)]
    unsupported = Source("unsupported", "external_registration.py", UNSUPPORTED_SOURCE)
    rejects_unsupported = not stateful_witnesses(unsupported, sha256(unsupported.text.encode()).hexdigest())
    audited = sum(case["adw"]["audited_witnesses"] for case in cases)
    passing = sum(case["adw"]["witnesses_passing_audit"] for case in cases)
    coverage = sum(bool(case["adw"]["witnesses_passing_audit"]) for case in cases)
    adw_lengths = [len(witness["events"]) for case in cases
                   for witness in case["adw"]["validated_witnesses"]]
    bank_lengths = [len(case["fixed_bank"]["events"]) for case in cases]
    result = {
        "hardware": platform.platform(),
        "python": platform.python_version(),
        "repeated_compilations_per_case": args.repeats,
        "cases": cases,
        "unsupported_abstentions": int(rejects_unsupported),
        "unsupported_cases": 1,
        "independently_audited_witnesses": audited,
        "witnesses_passing_audit": passing,
        "adw_supported_pairs_covered": coverage,
        "fixed_bank_supported_pairs_covered": len(cases),
        "supported_pairs": len(cases),
        "adw_median_witness_length": median(adw_lengths) if adw_lengths else None,
        "fixed_bank_median_witness_length": median(bank_lengths),
        "comparison_scope": (
            "The fixed prevalidated bank exhaustively labels the same fixture alphabets through "
            "depth two without candidate conditioning. Both methods may find equally short "
            "scenarios. This is a two-pair algorithm check, not an interview-quality comparison."
        ),
    }
    payload = json.dumps(result, indent=2, sort_keys=True) + "\n"
    if args.out:
        with args.out.open("x", encoding="utf-8") as stream:
            stream.write(payload)
    print(payload, end="")
    valid = (rejects_unsupported and coverage == len(cases) and audited == passing
             and all(case["adw"]["stable_over_repeats"] for case in cases))
    return 0 if valid else 1


if __name__ == "__main__":
    raise SystemExit(main())

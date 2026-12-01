"""Evaluate two hand-labeled hypotheses on a family authored after policy freeze."""
import argparse
from hashlib import sha256
from itertools import product
import json
from pathlib import Path

from forkpoint import stateful
from forkpoint.repository import Source


FROZEN_POLICY = "8484ff49b816e9b5ee88e9a27c0da6a863b5a064"
ALPHABET = ("merge", "poll")
SOURCE = """\
INITIAL_STATE = 0
EVENTS = ("merge", "poll")

def index_level(level, command):
    if command == "merge":
        if level < 1:
            return 1
        return 2
    if level == 0:
        return 0
    if level < 2:
        return 1
    return level
"""
UNMODELED = SOURCE.replace("return 2", "return load_level_from_database()", 1)

# Each row gives the hand-labeled next observation for merge and poll in that order.
REFERENCE = ((1, 0), (2, 1), (2, 2))
RIVALS = {
    "RESET_ON_FALLTHROUGH": ((1, 0), (2, 1), (2, 0)),
    "INITIAL_STATE_GUARDS": ((1, 0), (1, 0), (1, 0)),
}
EXPECTED = {"RESET_ON_FALLTHROUGH": 3, "INITIAL_STATE_GUARDS": 2}


def trace(table, events):
    state = 0
    observed = []
    for event in events:
        state = table[state][ALPHABET.index(event)]
        observed.append(state)
    return tuple(observed)


def independent_minimum(rival):
    for depth in range(1, max(EXPECTED.values()) + 1):
        for events in product(ALPHABET, repeat=depth):
            if trace(REFERENCE, events) != trace(rival, events):
                return depth
    return None


def case(text, path):
    source = Source("incremental-index", path, text)
    return stateful.stateful_witnesses(source, sha256(text.encode()).hexdigest())


def run():
    witnesses = {}
    for witness in case(SOURCE, "index_level.py"):
        name = witness.hypothesis.name
        if name in witnesses:
            raise AssertionError(f"received duplicate witness for hypothesis {name}")
        witnesses[name] = witness

    pairs = []
    for name, alternative in RIVALS.items():
        independent = independent_minimum(alternative)
        witness = witnesses.get(name)
        validated = False
        if witness:
            expected_reference_trace = trace(REFERENCE, witness.events)
            expected_alternative_trace = trace(alternative, witness.events)
            validated = (
                independent == EXPECTED[name] == len(witness.events)
                and witness.oracle.status == "validated"
                and witness.atom.alphabet == ALPHABET
                and witness.initial == 0
                and witness.reference_trace == expected_reference_trace
                and witness.alternative_trace == expected_alternative_trace
                and witness.expected != witness.alternative
            )
        pairs.append({
            "hypothesis": name, "expected_minimum": EXPECTED[name],
            "independent_minimum": independent, "independently_validated": validated,
            "events": witness.events if witness else (),
            "reference_trace": witness.reference_trace if witness else (),
            "alternative_trace": witness.alternative_trace if witness else (),
            "evaluated_steps": witness.search.evaluated_steps if witness else None,
        })
    unsupported = not case(UNMODELED, "external_state.py")
    return {
        "policy_revision_before_fixture_authoring": FROZEN_POLICY,
        "evaluated_core_module": str(Path(stateful.__file__).resolve()),
        "evaluated_core_module_sha256": sha256(Path(stateful.__file__).read_bytes()).hexdigest(),
        "supported_fixture_sha256": sha256(SOURCE.encode()).hexdigest(),
        "unsupported_fixture_sha256": sha256(UNMODELED.encode()).hexdigest(),
        "family": "incremental index lifecycle",
        "supported_pairs": len(RIVALS), "validated_pairs": sum(p["independently_validated"] for p in pairs),
        "unexpected_pairs": sorted(set(witnesses) - set(RIVALS)), "pairs": pairs,
        "unsupported_cases": 1, "unsupported_abstentions": int(unsupported),
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path)
    args = parser.parse_args()
    result = run()
    payload = json.dumps(result, indent=2, sort_keys=True) + "\n"
    if args.out:
        with args.out.open("x", encoding="utf-8") as stream:
            stream.write(payload)
    print(payload, end="")
    success = (result["supported_pairs"] == result["validated_pairs"]
               and result["unsupported_cases"] == result["unsupported_abstentions"]
               and not result["unexpected_pairs"])
    return 0 if success else 1


if __name__ == "__main__":
    raise SystemExit(main())

"""Measure bounded claim extraction on independently labeled paraphrases."""
import argparse
from collections import Counter
import json
from pathlib import Path

from forkpoint.claims import outcome, state_policy


def same(left, right):
    return type(left) is type(right) and left == right


def examples():
    return (
        ("branch result", lambda value: outcome(value, "branch", True, False, branch=True), True,
         ("Yes.", "The branch runs!", "It runs.", "Yeah.",
          "Yes, the condition is met.", "The branch is taken because the threshold has been reached."),
         ("It doesn't run.", "False.", "The branch isn't taken.")),
        ("fallthrough policy", lambda value: state_policy(value, "fallthrough"), "retain",
         ("It keeps the current state.", "The state stays the same.", "The previous state.",
          "It hangs onto the old state.", "It preserves its earlier result when nothing matches."),
         ("It returns the initial state.", "It resets to the initial state.")),
        ("guard policy", lambda value: state_policy(value, "guards", initial_guard=True), "retain",
         ("Current state.", "It uses the current state in the guards.",
          "It reads the previous state in the checks.",
          "It bases the check on the latest carried value."),
         ("The initial state.", "It uses the initial state in the checks.")),
        ("final state", lambda value: outcome(value, "relay", "relay", "wire", sequence=True), "relay",
         ("relay", "'relay'", "It ends in relay.", "The next state is relay.",
          "After the earlier event, relay is still active."),
         ("wire", "It ends in wire.")),
    )


def evaluate(interpret, answer, correct, expected_equivalent):
    proposition = interpret(answer)
    if proposition is None or not proposition.interpretations:
        label = "unresolved"
        judgments = ()
    else:
        judgments = proposition.interpretations
        if len(judgments) > 1:
            label = "unresolved"
        else:
            label = "matches" if same(judgments[0], correct) else "differs"
    return {
        "answer": answer, "expected": "matches" if expected_equivalent else "differs",
        "classification": label, "interpretations": judgments,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path)
    args = parser.parse_args()
    groups = []
    totals = Counter()
    for concept, interpret, correct, equivalent, changed in examples():
        rows = [evaluate(interpret, answer, correct, expected)
                for expected, variants in ((True, equivalent), (False, changed)) for answer in variants]
        groups.append({"concept": concept, "cases": rows})
        for row in rows:
            if row["classification"] == row["expected"]:
                totals[f'{row["expected"]}_correct'] += 1
            else:
                failure = "unresolved" if row["classification"] == "unresolved" else "incorrect"
                totals[f'{row["expected"]}_{failure}'] += 1

    result = {"groups": groups, "totals": dict(totals),
              "limitations": "Fixed English examples evaluate extraction coverage only."}
    payload = json.dumps(result, indent=2, sort_keys=True) + "\n"
    if args.out:
        with args.out.open("x", encoding="utf-8") as stream:
            stream.write(payload)
    print(payload, end="")
    return int(bool(totals["matches_incorrect"] or totals["differs_incorrect"]))


if __name__ == "__main__":
    raise SystemExit(main())

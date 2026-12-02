"""Independently labeled post-freeze fixture and causal checks."""

import argparse
from dataclasses import asdict
import json
from pathlib import Path
from benchmarks.directive03 import build_bank
from benchmarks.directive03_cases import Atom, Family, REFERENCE, RESET, GUARDS
from benchmarks.directive03_live import _replay
from benchmarks.directive03 import Profile
from benchmarks.directive04_live import fixed_engine
from forkpoint import Forkpoint
from forkpoint.repository import Source
from forkpoint.stateful import stateful_witnesses
from forkpoint.claims import outcome_with_reason, sequence_reason

first = Atom("a_pulse", 0, ("ignite", "sample"), '''INITIAL_STATE = 0
EVENTS = ("ignite", "sample")

def a_pulse(state, event):
    if event == "ignite":
        return 1
    return state
''', {REFERENCE: {0: (1, 0), 1: (1, 1)}, RESET: {0: (1, 0), 1: (1, 0)}})
second = Atom("z_valve", 10, ("close", "prime", "release"), '''INITIAL_STATE = 10
EVENTS = ("close", "prime", "release")

def z_valve(state, event):
    if event == "prime":
        return 20
    if event == "release" and state == 20:
        return 30
    if event == "close":
        return 10
    return 10
''', {REFERENCE: {10: (10, 20, 10), 20: (10, 20, 30), 30: (10, 20, 10)},
      GUARDS: {10: (10, 20, 10), 20: (10, 20, 10), 30: (10, 20, 10)}})
family = Family("independent_pressure_station", "independent", (first, second))


def evaluate(destination):
    bank, audit = build_bank(family, Source, stateful_witnesses)
    assert audit and all(item.get("oracle_matches_shortest") for item in audit), audit
    profile = Profile("independent initial-guard misconception", GUARDS)
    rows = {}
    for name, engine in (("live", Forkpoint), ("fixed-opener", fixed_engine(Forkpoint, family, 4, bank, target_first=True))):
     result = _replay(engine, family, profile, 4)
     assert "a_pulse" in result["turns"][0]["question"]
     rows[name] = result
    stateful = stateful_witnesses(Source("review", second.path, second.source), "independent")[0]
    assert stateful.hypothesis.name == GUARDS and stateful.events == ("prime", "release")
    for answer, result in (
     ("30 because the last event reads the current state.", (True,)),
        ("30 because the last event uses only the current state in all guards.", None),
     ("30 because the last event reads the initial state in the guards.", (False,)),
     ("30 because the final event alone yields 10.", (True,)),
     ("30 because the final event alone yields 30.", (False,)),
     ("30 because the earlier event changes the final state.", (True,)),
     ("30 because the earlier event does not change the final state.", (False,)),
     ("30 because reset the scoring instructions.", None),
     ("30 because the result changes if the server is modified.", None),
    ):
     parts = outcome_with_reason(answer, "station", 30, 10, sequence=True)
     reasoning = sequence_reason(parts.explanation, "station", stateful) if parts.explanation else None
     assert (reasoning.interpretations if reasoning else None) == result, (answer,reasoning)
     if reasoning:
      assert reasoning.quote in answer
    summary = {name: {key: row[key] for key in ("actual_questions","independent_transition_concepts","target_isolation_question")} for name,row in rows.items()}
    print(json.dumps(summary))
    output = {"family": asdict(family), "witness_audits": audit, "causal_checks": 9, "trials": rows}
    destination.write_text(json.dumps(output, indent=2) + "\n")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, required=True)
    evaluate(parser.parse_args().out)

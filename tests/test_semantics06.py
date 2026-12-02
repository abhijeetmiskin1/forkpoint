"""Independent proposition labels for scoped semantic verification."""

import unittest

from benchmarks.stateful_cases import HOLDOUT
from forkpoint.claims import (comparison_proposal, guard_reason, outcome_with_reason,
                              sequence_reason, state_policy)
from forkpoint.repository import Source
from forkpoint.semantics import Hypothesis
from forkpoint.stateful import stateful_witnesses
from forkpoint.witness import witnesses


def cases():
    source = Source("warehouse", "allocation.py", "def release(available):\n    return available >= 0\n")
    guard, = witnesses(source)
    transitions = stateful_witnesses(Source(HOLDOUT.name, "locker.py", HOLDOUT.source), "2" * 40)
    sequence = next(w for w in transitions if w.hypothesis is Hypothesis.INITIAL_STATE_GUARDS)

    def branch(text):
        return outcome_with_reason(text, "release", True, False, branch=True).outcome

    def integer(text):
        return outcome_with_reason(text, "inventory", 12, 10).outcome

    def policy(text):
        return state_policy(text, "locker")

    def reason(text):
        return guard_reason(text, "release", guard)

    def causal(text):
        return sequence_reason(text, sequence.atom_id, sequence)

    def proposal(text):
        claim = comparison_proposal(text, "available")
        return (claim.comparison, claim.boundary) if claim else ()

    return (
        ("equivalent", branch, "The guard passes.", (True,)),
        ("equivalent", branch, "False. Correction: The guard passes.", (True,)),
        ("equivalent", integer, "It returns `3 * (6 - 2)`.", (12,)),
        ("equivalent", policy, "Hangs onto its prior state.", ("retain",)),
        ("equivalent", reason, "`available` is at least zero.", (True,)),
        ("equivalent", reason, "0 is at most `available`.", (True,)),
        ("equivalent", causal, "The last event uses the current state for the guard.", (True,)),
        ("changed", branch, "The guard fails.", (False,)),
        ("changed", integer, "It returns 2 * (6 - 1).", (10,)),
        ("changed", branch, "True. I mean, false.", (False,)),
        ("changed", policy, "It returns to the original state.", ("reset",)),
        ("changed", reason, "`available` is not at least zero.", (False,)),
        ("changed", causal, "The last event uses the initial state for the guard.", (False,)),
        ("changed", causal, "Earlier events do not change the final result.", (False,)),
        ("unsupported", branch, "The guard passes unless the truck is late.", ()),
        ("unsupported", branch, "True before the shipment arrives.", ()),
        ("unsupported", branch, "True. Correction: false if the service retries.", ()),
        ("unsupported", reason, "`capacity` is at least zero.", ()),
        ("unsupported", reason, "`available` is at least `zero`.", ()),
        ("unsupported", reason, "`available` is not above zero.", ()),
        ("unsupported", causal, "The last event uses the initial state.", ()),
        ("unsupported", causal, "The earlier event changed the state because it was committed first.", ()),
        ("unsupported", policy, "It preserves its earlier result when nothing matches.", ()),
        ("uncertain", branch, "Maybe the guard passes.", ()),
        ("uncertain", branch, "False or true.", (False, True)),
        ("partial", branch, "The guard passes because stock is never negative.", (True,)),
        ("unsupported", reason, "Stock is never negative.", ()),
        ("proposal", proposal, "Replace the guard with `(3 * 2) <= available`.", (">=", 6)),
        ("unsupported", proposal, "Use cached_available >= 6", ()),
    )


def interpretations(proposition):
    if isinstance(proposition, tuple):
        return proposition
    return proposition.interpretations if proposition else ()


class ProofGeneralizationTest(unittest.TestCase):
    def test_scoped_propositions(self):
        for family, parse, answer, expected in cases():
            with self.subTest(family=family, answer=answer):
                proposition = parse(answer)
                self.assertEqual(interpretations(proposition), expected)
                if hasattr(proposition, "quote"):
                    self.assertIn(proposition.quote, answer)


if __name__ == "__main__":
    unittest.main()

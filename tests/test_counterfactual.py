import unittest

from forkpoint.counterfactual import counterfactual_scenarios, verify_threshold_proposal
from forkpoint.repository import Source


QUEUE = Source("counterfactual_fixture", "queue.py", """\
INITIAL_STATE = 0
EVENTS = (0, 1, 2, 3, 4, 5)

def step(state, event):
    if event >= 4:
        return 2
    if event >= 2 and state == 0:
        return 1
    if event >= 2 and state == 1:
        return 2
    if event == 0:
        return 0
    return state
""")
REVISION = "a" * 40


class CounterfactualTests(unittest.TestCase):
    def test_four_families_match_independent_transition_observations(self):
        # The table is hand-derived from the source, independently of IR or oracle.
        expected = {
            "threshold": ((4,), (4,), (2,), (1,)),
            "duplicate_event": ((2,), (2, 2), (1,), (1, 2)),
            "event_order": ((0, 2), (2, 0), (0, 1), (1, 0)),
            "initial_state": ((1,), (1,), (0,), (1,)),
        }
        cases = counterfactual_scenarios(QUEUE, REVISION)
        self.assertEqual(set(expected), {case.family for case in cases})
        self.assertEqual(len(cases), len({case.identifier for case in cases}))
        for case in cases:
            with self.subTest(family=case.family):
                self.assertEqual(
                    (case.original.events, case.changed.events, case.original_oracle.trace, case.changed_oracle.trace),
                    expected[case.family],
                )
                self.assertEqual(case.validation_status, "validated")
                self.assertEqual(case.atom.revision, REVISION)
                self.assertTrue(case.assumptions)
                self.assertEqual(case.evidence["path"], QUEUE.path)
        self.assertEqual([case.identifier for case in cases],
                         [case.identifier for case in counterfactual_scenarios(QUEUE, REVISION)])

    def test_alternate_adaptation_and_minimal_counterexample(self):
        case = next(case for case in counterfactual_scenarios(QUEUE, REVISION) if case.family == "threshold")
        self.assertEqual((case.threshold.old_operator, case.threshold.old_value), (">=", 4))
        self.assertEqual((case.threshold.new_operator, case.threshold.new_value), (">=", 5))
        alternative = verify_threshold_proposal(case, ">", 4)
        self.assertEqual(alternative.status, "agrees_in_bounds")
        wrong = verify_threshold_proposal(case, ">=", 4)
        self.assertEqual(wrong.status, "counterexample")
        self.assertEqual(wrong.scenario.events, (4,))
        self.assertEqual(wrong.target.trace, (1,))
        self.assertEqual(wrong.proposal.trace, (2,))
        self.assertEqual(verify_threshold_proposal(case, "==", 0).status, "unsupported")

    def test_no_counterfactuals_for_unsupported_external_state(self):
        dynamic = Source("counterfactual_fixture", "cache.py", """\
INITIAL_STATE = 0
EVENTS = (0, 1)

def step(state, event):
    if event == 0:
        return read_external_capacity()
    return state
""")
        self.assertEqual(counterfactual_scenarios(dynamic, REVISION), [])
        self.assertEqual(counterfactual_scenarios(QUEUE, REVISION, max_cases=0), [])
        self.assertEqual(len(counterfactual_scenarios(QUEUE, REVISION, max_cases=1)), 1)


if __name__ == "__main__":
    unittest.main()

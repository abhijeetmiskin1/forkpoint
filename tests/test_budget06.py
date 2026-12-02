"""Regression for consecutive unanswered counterfactuals in a real interview."""

import unittest

from benchmarks.directive03_live import PROFILES, _replay
from benchmarks.directive05_sealed_cases import SEALED
from forkpoint import Forkpoint


class EvidenceBudgetTests(unittest.TestCase):
    def test_switches_to_validated_guard_after_two_stalled_experiments(self):
        family = next(item for item in SEALED if item.name == "air_quality_sampling")
        profile = next(item for item in PROFILES if "initial-guard" in item.name)

        def run(policy):
            return _replay(lambda: Forkpoint(question_policy=policy), family, profile, 4,
                           diagnostics=True)

        before, after = run("hybrid"), run("budget")
        self.assertEqual([turn["stage"] for turn in before["turns"]],
                         ["policy", "counterfactual", "counterfactual", "counterfactual"])
        self.assertIsNone(before["target_isolation_question"])
        self.assertEqual(after["target_isolation_question"], 4)
        self.assertEqual(after["turns"][-1]["status"], "contradicted")
        self.assertEqual(after["turns"][-1]["decision"]["evidence_budget"]["consecutive_no_progress_turns"], 2)
        self.assertEqual(after["turns"], run("budget")["turns"])

    def test_question_limit_cannot_exceed_official_bound(self):
        for limit in (0, 11, True, 4.0):
            with self.subTest(limit=limit), self.assertRaises(ValueError):
                Forkpoint(question_policy="budget", question_limit=limit)


if __name__ == "__main__":
    unittest.main()

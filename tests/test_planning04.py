"""Regressions for coverage when an early answer resolves the opening hypothesis."""

import unittest
from unittest.mock import patch

from benchmarks.directive03 import Profile
from benchmarks.directive03_cases import DEVELOPMENT, GUARDS, RESET, VALIDATION
from benchmarks.directive03_live import _replay
from forkpoint import Forkpoint


class CoveragePlanningTests(unittest.TestCase):
    def test_independent_replay_covers_the_previously_missed_rivals(self):
        trials = (
            (DEVELOPMENT[0], GUARDS, "assign_equipment.py", "quarantine", 3),
            (VALIDATION[0], RESET, "reservation_fence.py", 1, 2),
            (VALIDATION[0], GUARDS, "reservation_fence.py", 2, 3),
        )
        for family, rival, source, expected, latest in trials:
            with self.subTest(family=family.name, rival=rival):
                report = _replay(Forkpoint, family, Profile(rival, rival), 4)
                detected = report["target_isolation_question"]
                self.assertIsNotNone(detected)
                self.assertLessEqual(detected, latest)
                turn = report["turns"][detected - 1]
                self.assertEqual(turn["stage"], "sequence")
                self.assertEqual(turn["status"], "contradicted")
                self.assertEqual(turn["oracle_expected"], expected)
                self.assertIn(source, {item.get("path") for item in turn["evidence"]})
                self.assertEqual(report["ownership"], "Inconclusive")

    def test_uncovered_areas_keep_reserved_turns(self):
        # One opening plus three reserved areas leaves no discretionary turn.
        with patch("forkpoint.interview.QUESTION_LIMIT", 4):
            report = _replay(Forkpoint, DEVELOPMENT[0], Profile("knowledgeable"), 4)
        self.assertEqual(report["actual_questions"], 4)
        self.assertEqual(report["turns"][1]["stage"], "contribution")
        self.assertEqual(report["turns"][2]["stage"], "counterfactual")
        self.assertIn("requirement", report["turns"][3]["question"])


if __name__ == "__main__":
    unittest.main()

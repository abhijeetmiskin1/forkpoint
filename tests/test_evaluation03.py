"""Evaluation invariants for independently scored Directive 03 fixtures."""

import unittest

from benchmarks.directive03 import BUDGETS, POLICIES, evaluate, exhaustive_minima
from benchmarks.directive03_cases import DEVELOPMENT, GUARDS, RESET, VALIDATION


class Directive03EvaluationTest(unittest.TestCase):
    def test_independent_minima_for_known_and_unsupported_families(self):
        self.assertEqual(exhaustive_minima(DEVELOPMENT[0].atoms[0], 1), {})
        self.assertEqual(exhaustive_minima(DEVELOPMENT[0].atoms[0], 2), {GUARDS: 2, RESET: 2})
        self.assertEqual(exhaustive_minima(VALIDATION[1].atoms[0], 6), {})

    def test_real_frontier_appears_in_paired_trials_under_equal_caps(self):
        report = evaluate(DEVELOPMENT + VALIDATION)
        self.assertEqual(report["witness_precision"], {"valid": 7, "emitted": 7})
        self.assertTrue(report["audit"][-1]["unsupported_abstained"])
        pairs = {}
        for trial in report["trials"]:
            key = (trial["family"], trial["opener"], trial["profile"], trial["budget"])
            pairs.setdefault(key, {})[trial["policy"]] = trial
            self.assertLessEqual(trial["actual_questions"], trial["budget"])
            self.assertEqual(trial["incorrect_contradictions"], 0)
        for policies in pairs.values():
            self.assertEqual(set(policies), set(POLICIES))
            openers = [tuple(trial["turns"][0].items()) for trial in policies.values() if trial["turns"]]
            if openers:
                self.assertTrue(all(opener == openers[0] for opener in openers))
        for budget in BUDGETS:
            pair = report["paired_misconception_isolation"][f"{budget}:P2-vs-B4"]
            self.assertEqual(pair["denominator"], 7)
            self.assertEqual(pair["wins"] + pair["ties"] + pair["losses"], 7)
        records = [trial["frontier_after_opening"] for trial in report["trials"]
                   if trial["policy"] == "P2" and trial.get("frontier_after_opening")]
        self.assertTrue(any(atom["eliminated_hypotheses"] for record in records for atom in record["atoms"]))
        self.assertTrue(any(atom["ambiguous_hypotheses"] for record in records for atom in record["atoms"]))


if __name__ == "__main__":
    unittest.main()

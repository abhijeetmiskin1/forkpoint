from pathlib import Path
import tempfile
import unittest

from benchmarks.directive03_cases import DEVELOPMENT
from benchmarks.directive03_live import _candidate
from forkpoint import Forkpoint
from forkpoint.strategy import QuestionOption, choose_strategy


class StrategyTest(unittest.TestCase):
    def decision(self, options, *, policy="hybrid", reserve=0, budget=2):
        return choose_strategy(options, policy=policy, session="fixture", turn=2,
                               budget=budget, obligations=("job_fit",), groups=("used",), reserve=reserve)

    def test_prefer_new_coverage_to_an_untargeted_repeat(self):
        options = (
            QuestionOption("repeat", "adaptive_discrimination", "used", False, False, True, known_pairs=2),
            QuestionOption("coverage", "structured_coverage", "new", True, True, True),
            QuestionOption("unsound", "adaptive_discrimination", "new", True, False, False,
                           known_pairs=99, targeted_pairs=99),
        )
        selected = self.decision(options)
        self.assertEqual(selected.selected_question_id, "coverage")
        rejections = dict(selected.rejected_alternatives)
        self.assertIn("proof", rejections["unsound"])
        self.assertIn("repeats", rejections["repeat"])

    def test_candidate_supported_disagreement_and_reserved_area(self):
        choice = QuestionOption("probe", "adaptive_discrimination", "used", False, False, True,
                                known_pairs=1, targeted_pairs=1)
        design = QuestionOption("design", "counterfactual_verification", "new", True, True, True)
        self.assertEqual(self.decision((choice, design)).selected_question_id, "probe")
        self.assertEqual(self.decision((choice, design), reserve=2).selected_question_id, "design")
        self.assertEqual(self.decision((choice, design), policy="coverage").selected_question_id, "design")
        self.assertIsNone(self.decision((choice, design), budget=0).selected_question_id)

    def test_clarification_is_eligibility_gated_and_deterministic(self):
        prompt = QuestionOption("clarify", "clarification", "used", False, False, True)
        first = self.decision((prompt,))
        self.assertEqual(first.selected_strategy, "clarification")
        self.assertEqual(self.decision((prompt,)), first)
        self.assertIsNone(self.decision((prompt,), policy="coverage").selected_strategy)

    def test_live_decision_and_replay_do_not_add_wire_fields_or_answers(self):
        with tempfile.TemporaryDirectory() as temporary:
            _, arguments = _candidate(Path(temporary), DEVELOPMENT[0])
            app = Forkpoint(question_policy="hybrid")
            app.start(**arguments)
            first = app.suggest()
            app.asked(first["question"])
            app.record("It returns the initial state.")
            next_prompt = app.suggest()
            status = app.experimental_status()
            replay = app.strategy_replay()
            self.assertEqual(set(next_prompt), {"question", "reason", "area", "project", "evidence"})
            self.assertEqual(status["strategy_decision"]["selected_strategy"], "adaptive_discrimination")
            self.assertEqual(status["strategy_decision"]["remaining_budget"], 9)
            self.assertEqual(replay["hybrid"]["question"], next_prompt["question"])
            self.assertEqual(set(replay), {"coverage", "hybrid", "adaptive", "counterfactual"})
            self.assertTrue(all(item["outcome_status"] == "unmeasured hypothetical question"
                                and "answer" not in item for item in replay.values()))
            self.assertEqual(len(app.state.turns), 1)
            self.assertEqual(app.suggest(), next_prompt)
            app.start(**arguments)
            self.assertNotIn("strategy_decision", app.experimental_status())


if __name__ == "__main__":
    unittest.main()

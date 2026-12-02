import unittest
from dataclasses import replace

from forkpoint.claims import comparison_proposal, guard_reason, outcome_with_reason
from forkpoint.frontier import HypothesisFrontier, Prediction, known_separations
from forkpoint.repository import Source
from forkpoint.semantics import Hypothesis, UNKNOWN
from forkpoint.stateful import stateful_witnesses
from forkpoint.witness import witnesses


SOURCE = Source("fixture", "controller.py", '''INITIAL_STATE = "idle"
EVENTS = ("advance", "wait", "inspect")

def next_state(previous, event):
    if event == "advance":
        return "armed"
    if event == "inspect" and previous == "armed":
        return "observed"
    if event == "inspect":
        return "idle"
    return previous
''')


class FrontierTest(unittest.TestCase):
    def setUp(self):
        self.bank = stateful_witnesses(SOURCE, "independent-synthetic-revision")
        self.rivals = {witness.hypothesis: witness for witness in self.bank}
        self.assertEqual(len(self.bank), 2)

    def test_two_candidate_explanations_pick_different_validated_scenarios(self):
        choices = []
        for label, alternative, answer in (
            ("reset", Hypothesis.RESET_ON_FALLTHROUGH, "The initial state."),
            ("initial_guards", Hypothesis.INITIAL_STATE_GUARDS, "It checks the initial state."),
        ):
            frontier = HypothesisFrontier(self.bank)
            witness = self.rivals[alternative]
            frontier.observe_policy(witness, (label,), answer=answer, quote=answer, turn=1)
            decision = frontier.choose(remaining=3, reserve=1)
            self.assertEqual(decision.witness.hypothesis, alternative)
            self.assertEqual(decision.witness.oracle.status, "validated")
            self.assertEqual(frontier.snapshot()["atoms"][0]["candidate_supported_hypotheses"],
                             [alternative.name])
            choices.append(decision.witness.events)
        self.assertNotEqual(*choices)

    def test_different_scope_and_ambiguous_answers_do_not_eliminate(self):
        frontier = HypothesisFrontier(self.bank)
        witness = self.bank[0]
        sentence = "Either current or initial."
        frontier.observe_policy(witness, ("retain",), answer=sentence, quote=sentence,
                                turn=1, scope_valid=False)
        self.assertFalse(frontier.status(witness.atom_id).eliminated)
        alternative = "reset" if witness.hypothesis is Hypothesis.RESET_ON_FALLTHROUGH else "initial_guards"
        frontier.observe_policy(witness, ("retain", alternative), answer=sentence, quote=sentence, turn=2)
        status = frontier.status(witness.atom_id)
        self.assertFalse(status.eliminated)
        self.assertIn(witness.hypothesis, status.ambiguous)
        self.assertIsNone(frontier.choose(remaining=1, reserve=1).witness)

    def test_reference_gate_and_unknown_typed_predictions(self):
        witness = self.bank[0]
        broken = replace(witness, oracle=replace(witness.oracle, status="unknown"))
        self.assertIsNone(HypothesisFrontier([broken]).choose(remaining=10).witness)
        predictions = (Prediction(Hypothesis.RETAIN_STATE, 0),
                       Prediction(Hypothesis.RESET_ON_FALLTHROUGH, False),
                       Prediction(Hypothesis.INITIAL_STATE_GUARDS, UNKNOWN))
        self.assertEqual(len(known_separations(predictions, tuple(Hypothesis))), 1)

    def test_verified_observation_removes_only_its_scoped_rival(self):
        frontier = HypothesisFrontier(self.bank)
        witness = self.bank[0]
        answer = "It uses the carried state."
        frontier.observe_policy(witness, ("retain",), answer=answer, quote=answer, turn=1)
        status = frontier.status(witness.atom_id)
        self.assertEqual(status.eliminated, (witness.hypothesis,))
        self.assertIn(Hypothesis.RETAIN_STATE, status.active)


class AnswerCompositionTest(unittest.TestCase):
    def test_explanation_and_outcome_have_independent_exact_spans(self):
        witness = witnesses(Source("project", "guard.py", "def check(n):\n    return n < 0\n"))[0]
        answer = "No, the branch is not taken because n < 0 evaluates to false."
        parts = outcome_with_reason(answer, "guard", False, True, branch=True)
        self.assertEqual(parts.outcome.interpretations, (False,))
        self.assertIn(parts.outcome.quote, answer)
        reason = guard_reason(parts.explanation, "guard", witness)
        self.assertEqual(reason.interpretations, (True,))
        self.assertIn(reason.quote, answer)
        wrong = guard_reason("n < 0 is true", "guard", witness)
        self.assertEqual(wrong.interpretations, (False,))

    def test_qualification_and_quoted_whitespace_are_preserved(self):
        parts = outcome_with_reason("Yes because x changes if another task starts.",
                                    "guard", False, True, branch=True)
        self.assertIsNone(parts.outcome)
        parts = outcome_with_reason("'x  y'", "state", "x  y", "x y", sequence=True)
        self.assertEqual(parts.outcome.interpretations, ("x  y",))
        math = outcome_with_reason("2 * (3 + 2)", "state", 10, 9, sequence=True)
        self.assertEqual(math.outcome.interpretations, (10,))

    def test_safe_comparison_proposals(self):
        quote = "Use `7 + 1 <= event`."
        proposal = comparison_proposal(quote, "event")
        self.assertEqual((proposal.comparison, proposal.boundary, proposal.quote), (">=", 8, quote))
        self.assertIsNone(comparison_proposal("event < calculate()", "event"))
        self.assertIsNone(comparison_proposal("event >= 100 if warm", "event"))


if __name__ == "__main__":
    unittest.main()

"""Check scoped branch outcomes and neighboring conditional language."""

import unittest

from forkpoint.claims import outcome_with_reason, state_policy


class CampaignSemanticsTest(unittest.TestCase):
    def test_explicit_branch_truth(self):
        cases = (
            ("The guard evaluates to true.", True),
            ("The condition evaluates to false.", False),
            ("The guard does not pass.", False),
            ("The guard does not pass if the cache is absent.", None),
            ("The guard evaluates to true only after a retry.", None),
            ("The cache flag evaluates to true.", None),
        )
        for answer, expected in cases:
            with self.subTest(answer=answer):
                claim = outcome_with_reason(answer, "eligible", True, False, branch=True).outcome
                values = claim.interpretations if claim else ()
                self.assertEqual(values, () if expected is None else (expected,))

    def test_current_state_preservation_preserves_scope(self):
        claim = state_policy("It keeps the state as it was.", "advance")
        self.assertEqual(claim.interpretations, ("retain",))
        self.assertIsNone(state_policy("It keeps the state as it was if the queue is empty.", "advance"))

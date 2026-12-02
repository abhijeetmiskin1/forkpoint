import unittest

from forkpoint.assessment import adaptation_requirement, trace_requirement


class AssessmentCampaignTest(unittest.TestCase):
    def test_single_trace_does_not_establish_compound_skills(self):
        self.assertTrue(trace_requirement("Predict Python boundary conditions.", False))
        self.assertTrue(trace_requirement("Trace Java state transitions.", True, "Java"))
        for criterion in (
            "Tracing and testing Python boundary conditions.",
            "Read and debug Python control flow.",
            "Understanding and optimizing Java state transitions.",
            "Predict Python guards for deployment.",
        ):
            with self.subTest(criterion=criterion):
                self.assertFalse(trace_requirement(criterion, "state" in criterion,
                                                   "Java" if "Java" in criterion else "Python"))

    def test_bounded_threshold_change_does_not_establish_architecture(self):
        self.assertTrue(adaptation_requirement("Adjust a Python threshold."))
        self.assertFalse(adaptation_requirement("Adjust a Python threshold for architectural redesign."))
        self.assertFalse(adaptation_requirement("Change a Python boundary and deploy the result."))

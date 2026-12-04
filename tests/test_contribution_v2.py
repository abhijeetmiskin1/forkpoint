"""Contribution claims cite only explicitly attributable source entities."""

import unittest

from forkpoint.contribution import contribution_scope
from forkpoint.preparation import Project
from forkpoint.repo_intelligence import inspect_repository
from forkpoint.repository import Snapshot, Source


class ContributionAssessmentTest(unittest.TestCase):
    def setUp(self):
        sources = Snapshot(sources=(
            Source("ledger", "delivery/routing.py", "from metrics import watch\ndef normalize(n):\n    return n > 0\n"),
            Source("ledger", "history/routing.py", "def normalize(n):\n    return n >= 0\n"),
            Source("ledger", "metrics.py", "class Reporter:\n    pass\n"),
        ))
        self.project = Project("Ledger", "ledger", {}, sources, None, 0, inspect_repository(sources))

    def test_exact_path_disambiguates_a_duplicate_name(self):
        answer = "I wrote the function `normalize` in `delivery/routing.py`."
        scope = contribution_scope(self.project, answer)
        self.assertEqual((scope.project, scope.kind, scope.entity, scope.quote),
                         ("Ledger", "implementation", "normalize", answer))
        self.assertEqual(scope.code_refs,
                         ({"type": "code", "repo": "ledger", "path": "delivery/routing.py",
                           "start_line": 2, "end_line": 2},))
        self.assertEqual(contribution_scope(self.project, "I wrote normalize.").code_refs, ())

    def test_mismatched_path_type_and_import_stay_unresolved(self):
        for answer in (
            "I implemented function normalize in metrics.py.",
            "I implemented function normalize in ../delivery/routing.py.",
            "I implemented the function Reporter in metrics.py.",
            "I wrote metrics.watch.",
        ):
            with self.subTest(answer=answer):
                self.assertEqual(contribution_scope(self.project, answer).code_refs, ())

    def test_exact_module_and_testing_artifact_preserve_roles(self):
        module = contribution_scope(self.project, "I maintained module metrics.py.")
        self.assertEqual(module.kind, "maintenance")
        self.assertEqual(module.code_refs[0]["path"], "metrics.py")
        testing = contribution_scope(self.project, "I wrote tests for normalize in history/routing.py.")
        self.assertEqual(testing.kind, "testing")
        self.assertEqual(testing.code_refs[0]["path"], "history/routing.py")
        self.assertIsNone(contribution_scope(self.project, "I wrote the function `normalize."))

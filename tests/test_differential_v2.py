import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest

from forkpoint.differential import compare_implementations
from forkpoint.stateful import SearchLimits


ROUTE = """\
INITIAL_STATE = "paused"
EVENTS = ("arm", "publish", "drop")

def process(state, event):
    if event == "arm":
        return "ready"
    if event == "publish" and state == "ready":
        return "live"
    if event == "drop":
        return "paused"
    return state
"""


class DifferentialTests(unittest.TestCase):
    def setUp(self):
        directory = TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)
        self.old = self.root / "gateway"
        self.new = self.root / "edge"
        self.old_path = "gateway/routing.py"
        self.new_path = "edge/dispatch.py"

    @staticmethod
    def git(repo, *args):
        return subprocess.check_output([
            "git", "-C", str(repo), "-c", "user.name=Fixture",
            "-c", "user.email=fixture@example.invalid", "-c", "commit.gpgsign=false",
            "-c", "core.hooksPath=/dev/null", *args,
        ], text=True).strip()

    def write_committed(self, repo, relative, contents):
        path = repo / relative
        path.parent.mkdir(parents=True)
        self.git(repo, "init", "-q", "-b", "main")
        path.write_text(contents)
        self.git(repo, "add", "--", relative)
        self.git(repo, "commit", "-qm", "Record fixture")
        return self.git(repo, "rev-parse", "HEAD")

    def compare(self, right_function="accept", **kwargs):
        return compare_implementations(
            {"name": "gateway", "path": str(self.old)}, self.old_path, "process",
            {"name": "edge", "path": str(self.new)}, self.new_path, right_function,
            authorized_root=self.root, **kwargs,
        )

    def test_committed_pair_has_two_event_difference_and_exact_references(self):
        old = self.write_committed(self.old, self.old_path, ROUTE)
        new = self.write_committed(
            self.new, self.new_path,
            ROUTE.replace('"drop")', '"purge")').replace("process(", "accept(")
            .replace('return "live"', 'return "paused"'),
        )
        # Working-tree contents deliberately erase the difference.
        (self.new / self.new_path).write_text(ROUTE.replace("process(", "accept("))
        result = self.compare()
        self.assertEqual(result.status, "changed")
        finding = result.finding
        self.assertEqual((result.left_revision, result.right_revision), (old, new))
        self.assertEqual(finding.alphabet, ("arm", "publish"))
        self.assertEqual(finding.events, ("arm", "publish"))
        self.assertEqual(finding.previous_trace, ("ready", "live"))
        self.assertEqual(finding.current_trace, ("ready", "paused"))
        self.assertEqual(finding.previous.path, self.old_path)
        self.assertEqual(finding.current.path, self.new_path)
        self.assertEqual(finding.previous.spans[0], (4, 11))
        self.assertEqual(finding.current.spans[0], (4, 11))
        self.assertEqual(finding.oracle_method, "restricted_python_source_replay")
        self.assertEqual(self.compare(limits=SearchLimits(max_steps=1)).status, "budget_exhausted")

    def test_no_difference_is_bounded_by_shared_domain(self):
        self.write_committed(self.old, self.old_path, ROUTE)
        self.write_committed(
            self.new, self.new_path,
            ROUTE.replace("process(", "accept(").replace('"drop")', '"purge")')
            .replace('event == "drop"', 'event == "purge"').replace('return "paused"', 'return "live"'),
        )
        result = self.compare()
        self.assertEqual(result.status, "equivalent_in_bounds")
        self.assertEqual(result.finding.alphabet, ("arm", "publish"))
        self.assertNotIn("purge", result.finding.alphabet)
        payload = subprocess.check_output([
            sys.executable, "-m", "forkpoint.differential",
            str(self.old), self.old_path, "process", str(self.new), self.new_path, "accept",
            "--authorized-root", str(self.root),
        ], text=True)
        self.assertEqual(json.loads(payload)["status"], "equivalent_in_bounds")

    def test_unsupported_dynamic_result_and_missing_authorization(self):
        self.write_committed(self.old, self.old_path, ROUTE)
        self.write_committed(
            self.new, self.new_path,
            ROUTE.replace("process(", "accept(").replace('return "live"', "return lookup(state)"),
        )
        self.assertEqual(self.compare().status, "unsupported")
        self.assertIsNone(self.compare().finding)
        denied = compare_implementations(
            {"name": "gateway", "path": str(self.old)}, self.old_path, "process",
            {"name": "edge", "path": str(self.new)}, self.new_path, "accept",
            authorized_root=self.old,
        )
        self.assertIsNone(denied.right_revision)
        self.assertEqual(denied.status, "unsupported")

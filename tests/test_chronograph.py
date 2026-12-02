import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest

from forkpoint.chronograph import analyze_history
from forkpoint.stateful import SearchLimits


RETRY = """\
INITIAL_STATE = "retrying"
EVENTS = (0, 2, 3, 4, 8)

def retry(state, failures):
    if failures > 3:
        return "stopped"
    return state
"""

LOCK = """\
INITIAL_STATE = "locked"
EVENTS = ("authorize", "open", "close")

def lock(state, event):
    if event == "authorize":
        return "authorized"
    if event == "open" and state == "authorized":
        return "open"
    if event == "close":
        return "locked"
    return state
"""


class ChronographTests(unittest.TestCase):
    def setUp(self):
        directory = TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)
        self.repo = self.root / "repo"
        self.repo.mkdir()
        self.git("init", "-q", "-b", "main")

    def git(self, *arguments):
        return subprocess.check_output(
            ["git", "-C", self.repo, "-c", "user.name=History Fixture",
             "-c", "user.email=fixture@example.invalid", "-c", "commit.gpgsign=false",
             "-c", "core.hooksPath=/dev/null", *arguments],
            text=True,
        ).strip()

    def commit(self, path, contents):
        file = self.repo / path
        file.parent.mkdir(parents=True, exist_ok=True)
        file.write_text(contents, encoding="utf-8")
        self.git("add", "--", path)
        self.git("commit", "-qm", "Record synthetic history")
        return self.git("rev-parse", "HEAD")

    def compare(self, path, **kwargs):
        return analyze_history({"name": "fixture", "path": str(self.repo)}, path,
                               authorized_root=self.root, **kwargs)

    def test_retry_boundary_uses_committed_code_and_two_revision_spans(self):
        path = "src/retry.py"
        old = self.commit(path, RETRY)
        new = self.commit(path, "\n" + RETRY.replace("> 3", ">= 3"))
        (self.repo / path).write_text(RETRY.replace("> 3", "> 6"), encoding="utf-8")
        self.git("pack-refs", "--all")

        analysis = self.compare(path)
        finding, = analysis.findings
        self.assertEqual((analysis.previous_revision, analysis.current_revision), (old, new))
        self.assertEqual((finding.previous.revision, finding.current.revision), (old, new))
        self.assertEqual((finding.previous.spans[0], finding.current.spans[0]), ((4, 7), (5, 8)))
        self.assertEqual(finding.status, "changed")
        self.assertEqual(finding.events, (3,))
        self.assertEqual(finding.previous_trace, ("retrying",))
        self.assertEqual(finding.current_trace, ("stopped",))
        self.assertEqual(finding.oracle_method, "restricted_python_source_replay")

    def test_lock_requires_two_events_and_honors_depth_limit(self):
        path = "lock.py"
        self.commit(path, LOCK)
        self.commit(path, LOCK.replace('return "open"', 'return "locked"'))
        finding, = self.compare(path, function="lock").findings
        self.assertEqual(finding.status, "changed")
        self.assertEqual(finding.events, ("authorize", "open"))
        self.assertEqual(finding.previous_trace, ("authorized", "open"))
        self.assertEqual(finding.current_trace, ("authorized", "locked"))
        bounded, = self.compare(path, limits=SearchLimits(max_depth=1)).findings
        self.assertEqual(bounded.status, "equivalent_in_bounds")
        limited, = self.compare(path, limits=SearchLimits(max_steps=1)).findings
        self.assertEqual(limited.status, "budget_exhausted")

    def test_semantic_no_change_and_unsupported_versions(self):
        path = "retry.py"
        self.commit(path, RETRY)
        self.commit(path, RETRY.replace("> 3", ">= 4"))
        finding, = self.compare(path).findings
        self.assertEqual(finding.status, "equivalent_in_bounds")
        self.assertEqual(finding.events, ())
        self.assertGreater(finding.evaluated_steps, 0)
        self.commit(path, RETRY.replace('return "stopped"', "return read_external_limit()"))
        unsupported, = self.compare(path, function="retry").findings
        self.assertEqual(unsupported.status, "unsupported")
        self.assertIsNone(unsupported.current)

    def test_inferred_representatives_detect_threshold_change_without_event_declaration(self):
        inferred = RETRY.replace("EVENTS = (0, 2, 3, 4, 8)\n", "")
        self.commit("retry.py", inferred)
        self.commit("retry.py", inferred.replace("> 3", "> 5"))
        finding, = self.compare("retry.py").findings
        self.assertEqual(finding.status, "changed")
        self.assertEqual(finding.domain, "Union of inferred finite representatives")
        self.assertEqual(finding.events, (4,))
        self.assertEqual((finding.previous_trace, finding.current_trace), (("stopped",), ("retrying",)))

    def test_root_and_literal_path_are_enforced(self):
        path = "retry.py"
        self.commit(path, RETRY)
        self.commit(path, RETRY.replace("> 3", ">= 3"))
        self.assertEqual(self.compare("../retry.py").status, "unsupported")
        self.assertEqual(self.compare(":(literal)retry.py").status, "unsupported")
        outside = self.root / "outside"
        outside.mkdir()
        unauthorized = analyze_history({"name": "fixture", "path": str(self.repo)}, path,
                                       authorized_root=outside)
        self.assertEqual(unauthorized.status, "unsupported")
        self.assertIsNone(unauthorized.current_revision)
        result = subprocess.run(
            [sys.executable, "-m", "forkpoint.chronograph", str(self.repo), path,
             "--authorized-root", str(self.root), "--function", "retry"],
            text=True, capture_output=True, check=True,
        )
        payload = json.loads(result.stdout)
        self.assertEqual(payload["findings"][0]["events"], [3])
        self.assertEqual(payload["findings"][0]["previous"]["path"], path)


if __name__ == "__main__":
    unittest.main()

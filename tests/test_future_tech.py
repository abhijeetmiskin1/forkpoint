"""Tests for content-addressed analysis caching, regression export, and AI-agent claim verification."""

import ast
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest

from forkpoint.cache import cache_stats, clear_cache
from forkpoint.export import export_regression_tests, export_witness_bundle, verify_agent_claim
from forkpoint.repository import Source
from forkpoint.stateful import stateful_witnesses


REVISION = "b" * 40
STATE_CODE = '''\
INITIAL_STATE = "open"
EVENTS = ("close", "tick")

def transition(state, event):
    if event == "close":
        return "closed"
    if event == "tick" and state == "closed":
        return "processing"
    if event == "tick" and state == "processing":
        return "closed"
    return state
'''
BOUNDARY_CODE = """\
def gate(limit):
    return "allow" if limit <= 10 else "deny"
"""


class FutureTechTests(unittest.TestCase):
    def setUp(self):
        clear_cache()

    def test_content_addressed_cache_hits_and_invalidates_on_content_change(self):
        src1 = Source("repo", "state.py", STATE_CODE)
        first = stateful_witnesses(src1, REVISION)
        after_cold = cache_stats()
        self.assertEqual(after_cold["misses"], 1)
        self.assertEqual(after_cold["hits"], 0)

        second = stateful_witnesses(src1, REVISION)
        after_warm = cache_stats()
        self.assertEqual(first, second)
        self.assertEqual(after_warm["hits"], 1)
        self.assertEqual(after_warm["misses"], 1)

        # Modified source text must miss and compute fresh results.
        src2 = Source("repo", "state.py", STATE_CODE.replace('"processing"', '"active"'))
        third = stateful_witnesses(src2, REVISION)
        self.assertNotEqual(third[0].expected, first[0].expected)
        self.assertEqual(cache_stats()["misses"], 2)

    def test_verify_agent_claim_boundary_state_and_idempotence(self):
        boundary_src = Source("repo", "gate.py", BOUNDARY_CODE)
        ok = verify_agent_claim(
            boundary_src, REVISION, function="gate", claim_kind="boundary_return",
            argument=10, claimed_output="allow",
        )
        self.assertEqual(ok.status, "verified")
        self.assertEqual(len(ok.certificate_sha256), 64)
        self.assertEqual(ok.counterexample, ())

        bad = verify_agent_claim(
            boundary_src, REVISION, function="gate", claim_kind="boundary_return",
            argument=10, claimed_output="deny",
        )
        self.assertEqual(bad.status, "refuted")
        self.assertEqual(bad.expected, "allow")
        self.assertEqual(bad.counterexample, (10,))

        state_src = Source("repo", "state.py", STATE_CODE)
        trace_ok = verify_agent_claim(
            state_src, REVISION, function="transition", claim_kind="state_trace",
            events=("close", "tick"), claimed_output="processing",
        )
        self.assertEqual(trace_ok.status, "verified")

        trace_bad = verify_agent_claim(
            state_src, REVISION, function="transition", claim_kind="state_trace",
            events=("close", "tick"), claimed_output="closed",
        )
        self.assertEqual(trace_bad.status, "refuted")
        self.assertEqual(trace_bad.counterexample, ("close", "tick"))

        idem_bad = verify_agent_claim(
            state_src, REVISION, function="transition", claim_kind="idempotent",
            claimed_output=True,
        )
        self.assertEqual(idem_bad.status, "refuted")
        self.assertEqual(idem_bad.counterexample, ("close", "tick", "tick"))

        abstained = verify_agent_claim(
            boundary_src, REVISION, function="missing_fn", claim_kind="boundary_return",
            argument=10, claimed_output="allow",
        )
        self.assertEqual(abstained.status, "abstained")

    def test_export_regression_tests_and_cli_bundle(self):
        src = Source("repo", "state.py", STATE_CODE)
        code = export_regression_tests(src, REVISION)
        # Exported Python unittest file must parse cleanly as valid Python syntax.
        ast.parse(code)
        self.assertIn("class ForkpointRegressionTests", code)
        self.assertIn("test_stateful_1_transition", code)
        self.assertIn("test_idempotence_1_transition", code)

        bundle = export_witness_bundle(src, REVISION)
        self.assertEqual(len(bundle["bundle_sha256"]), 64)
        self.assertTrue(bundle["stateful_witnesses"])
        self.assertEqual(bundle["idempotence_findings"][0]["status"], "counterexample")

        with TemporaryDirectory() as directory:
            root = Path(directory)
            repo = root / "demo"
            repo.mkdir()
            for cmd in (
                ["git", "-C", str(repo), "init", "-q", "-b", "main"],
                ["git", "-C", str(repo), "config", "user.name", "Test"],
                ["git", "-C", str(repo), "config", "user.email", "test@example.invalid"],
            ):
                subprocess.run(cmd, check=True)
            (repo / "state.py").write_text(STATE_CODE, encoding="utf-8")
            subprocess.run(["git", "-C", str(repo), "add", "state.py"], check=True)
            subprocess.run(["git", "-C", str(repo), "commit", "-qm", "init"], check=True)
            out = subprocess.check_output([
                sys.executable, "-m", "forkpoint.export", str(repo), "state.py",
                "--authorized-root", str(root), "--format", "json",
            ], text=True)
            parsed = json.loads(out)
            self.assertEqual(parsed["path"], "state.py")
            self.assertTrue(parsed["stateful_witnesses"])

    def test_off_boundary_claim_verification_and_reversed_python_guard(self):
        rev_src = Source("repo", "rev.py", "def tier(score):\n    if 90 <= score:\n        return 'gold'\n    return 'standard'\n")
        ok_above = verify_agent_claim(
            rev_src, REVISION, function="tier", claim_kind="boundary_return",
            argument=95, claimed_output="gold",
        )
        self.assertEqual(ok_above.status, "verified")
        ok_below = verify_agent_claim(
            rev_src, REVISION, function="tier", claim_kind="boundary_return",
            argument=89, claimed_output="standard",
        )
        self.assertEqual(ok_below.status, "verified")
        refuted = verify_agent_claim(
            rev_src, REVISION, function="tier", claim_kind="boundary_return",
            argument=90, claimed_output="standard",
        )
        self.assertEqual(refuted.status, "refuted")
        self.assertEqual(refuted.expected, "gold")

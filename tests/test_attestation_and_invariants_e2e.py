"""End-to-end tests for in-toto Statement v1 attestations, tamper detection, and invariant SARIF rules."""

import copy
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest

from forkpoint.attestation import (
    INTOTO_STATEMENT_TYPE, to_intoto_statement,
    verify_audit_integrity, verify_certificate_integrity,
)
from forkpoint.audit import audit_repository, render_audit_html
from forkpoint.export import verify_agent_claim
from forkpoint.repository import Source
from forkpoint.sarif import render_audit_sarif


CODE = '''\
INITIAL_STATE = "open"
EVENTS = ("close", "tick")

def transition(state, event):
    if event == "close":
        return "closed"
    if event == "tick" and state == "closed":
        return "processing"
    if event == "tick" and state == "processing":
        return "closed"
    if state == "archived":
        return "deleted"
    return state
'''


class AttestationAndInvariantsE2ETests(unittest.TestCase):
    def test_intoto_statement_tamper_detection_and_sarif_fp006_fp007(self):
        with TemporaryDirectory() as directory:
            root = Path(directory)
            repo = root / "attested"
            repo.mkdir()
            for cmd in (
                ["git", "-C", str(repo), "init", "-q", "-b", "main"],
                ["git", "-C", str(repo), "config", "user.name", "Test"],
                ["git", "-C", str(repo), "config", "user.email", "test@example.invalid"],
            ):
                subprocess.run(cmd, check=True)
            (repo / "router.py").write_text(CODE, encoding="utf-8")
            subprocess.run(["git", "-C", str(repo), "add", "router.py"], check=True)
            subprocess.run(["git", "-C", str(repo), "commit", "-qm", "init"], check=True)

            report = audit_repository(repo, authorized_root=root)
            self.assertTrue(verify_audit_integrity(report)["valid"])
            self.assertEqual(report["summary"]["commutativity_counterexamples"], 1)
            self.assertEqual(report["summary"]["dead_state_functions"], 1)
            self.assertTrue(report["scorecard"]["zero_execution_guarantee"])

            # Tampering a single field must fail verification.
            tampered = copy.deepcopy(report)
            tampered["files_indexed"] = 999
            self.assertFalse(verify_audit_integrity(tampered)["valid"])

            # in-toto Statement v1 conformance
            stmt = to_intoto_statement(report)
            self.assertEqual(stmt["_type"], INTOTO_STATEMENT_TYPE)
            self.assertEqual(stmt["subject"][0]["name"], "attested")
            self.assertIn("gitCommit", stmt["subject"][0]["digest"])
            self.assertTrue(stmt["predicate"]["integrity_verified"])

            # SARIF 2.1.0 includes FP006 (commutativity) and FP007 (dead state)
            sarif = render_audit_sarif(report)
            rule_ids = {r["ruleId"] for r in sarif["runs"][0]["results"]}
            self.assertTrue({"FP002", "FP004", "FP006", "FP007"} <= rule_ids)

            # HTML dashboard renders commutativity, dead state, and in-toto download
            doc = render_audit_html(report)
            self.assertIn("Order-Dependence (Commutativity)", doc)
            self.assertIn("Dead State Detected", doc)
            self.assertIn("Download in-toto v1", doc)

            # CLI --format intoto works end-to-end
            out = subprocess.check_output([
                sys.executable, "-m", "forkpoint.audit", str(repo),
                "--authorized-root", str(root), "--format", "intoto",
            ], text=True)
            parsed = json.loads(out)
            self.assertEqual(parsed["_type"], INTOTO_STATEMENT_TYPE)

    def test_claim_certificate_integrity_verification(self):
        cert = verify_agent_claim(
            Source("repo", "router.py", CODE), "e" * 40,
            function="transition", claim_kind="state_trace",
            events=("close", "tick"), claimed_output="processing",
        ).to_dict()
        self.assertTrue(verify_certificate_integrity(cert)["valid"])
        tampered = copy.deepcopy(cert)
        tampered["status"] = "refuted"
        self.assertFalse(verify_certificate_integrity(tampered)["valid"])

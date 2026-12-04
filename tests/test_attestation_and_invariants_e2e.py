"""End-to-end tests for in-toto Statement v1 attestations, tamper detection, CI policy gates, MCP v2.4, and invariant SARIF rules."""

import copy
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest

from forkpoint import __version__
from forkpoint.attestation import (
    INTOTO_STATEMENT_TYPE, to_intoto_statement,
    verify_audit_integrity, verify_certificate_integrity, verify_payload_integrity,
)
from forkpoint.audit import audit_repository, evaluate_policy_gate, render_audit_html
from forkpoint.export import verify_agent_claim
from forkpoint.mcp_server import handle_message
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
    def test_intoto_statement_tamper_detection_policy_gate_and_sarif_fp006_fp007(self):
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
            self.assertEqual(report["scorecard"]["total_invariant_violations"], 3)
            self.assertTrue(report["scorecard"]["zero_execution_guarantee"])

            # Policy gate passes for regressions (0) and fails for invariants (3).
            self.assertTrue(evaluate_policy_gate(report, ["regressions"])["passed"])
            gate = evaluate_policy_gate(report, ["invariants"])
            self.assertFalse(gate["passed"])
            self.assertEqual(gate["triggered"]["dead_state_functions"], 1)

            # CLI --fail-on exits 2 when violated, and attestation CLI verifies saved JSON.
            audit_json = root / "audit.json"
            proc = subprocess.run([
                sys.executable, "-m", "forkpoint.audit", str(repo),
                "--authorized-root", str(root), "--format", "json",
                "--out", str(audit_json), "--fail-on", "invariants",
            ], capture_output=True, text=True)
            self.assertEqual(proc.returncode, 2)
            verify_proc = subprocess.run([
                sys.executable, "-m", "forkpoint.attestation", str(audit_json),
            ], capture_output=True, text=True)
            self.assertEqual(verify_proc.returncode, 0)
            self.assertTrue(json.loads(verify_proc.stdout)["valid"])

            # Tampering a single field must fail verification.
            tampered = copy.deepcopy(report)
            tampered["files_indexed"] = 999
            self.assertFalse(verify_audit_integrity(tampered)["valid"])
            self.assertEqual(verify_payload_integrity(tampered)["kind"], "audit_report")

            # in-toto Statement v1 conformance with unified version
            stmt = to_intoto_statement(report)
            self.assertEqual(stmt["_type"], INTOTO_STATEMENT_TYPE)
            self.assertEqual(stmt["predicate"]["verifier"]["version"], __version__)
            self.assertEqual(stmt["subject"][0]["name"], "attested")
            self.assertIn("gitCommit", stmt["subject"][0]["digest"])
            self.assertTrue(stmt["predicate"]["integrity_verified"])

            # SARIF 2.1.0 includes FP006 (commutativity), FP007 (dead state), and unified version
            sarif = render_audit_sarif(report)
            self.assertEqual(sarif["runs"][0]["tool"]["driver"]["version"], __version__)
            rule_ids = {r["ruleId"] for r in sarif["runs"][0]["results"]}
            self.assertTrue({"FP002", "FP004", "FP006", "FP007"} <= rule_ids)

            # HTML dashboard shows accurate total invariant count (3) and .intoto.json download
            doc = render_audit_html(report)
            self.assertIn("Order-Dependence (Commutativity)", doc)
            self.assertIn("Dead State Detected", doc)
            self.assertIn("Invariants (3)", doc)
            self.assertIn("-forkpoint.intoto.json", doc)

            # MCP ping, format="sarif", and forkpoint_verify_integrity
            ping = handle_message({"jsonrpc": "2.0", "id": 9, "method": "ping"}, root)
            self.assertEqual(ping["result"], {})
            mcp_sarif = handle_message({
                "jsonrpc": "2.0", "id": 10, "method": "tools/call",
                "params": {"name": "forkpoint_audit_repo", "arguments": {"repo_path": str(repo), "format": "sarif"}},
            }, root)
            self.assertEqual(json.loads(mcp_sarif["result"]["content"][0]["text"])["version"], "2.1.0")
            mcp_verify = handle_message({
                "jsonrpc": "2.0", "id": 11, "method": "tools/call",
                "params": {"name": "forkpoint_verify_integrity", "arguments": {"payload": report}},
            }, root)
            self.assertTrue(json.loads(mcp_verify["result"]["content"][0]["text"])["valid"])

    def test_claim_certificate_integrity_verification(self):
        cert = verify_agent_claim(
            Source("repo", "router.py", CODE), "e" * 40,
            function="transition", claim_kind="state_trace",
            events=("close", "tick"), claimed_output="processing",
        ).to_dict()
        self.assertTrue(verify_certificate_integrity(cert)["valid"])
        self.assertEqual(verify_payload_integrity(cert)["kind"], "claim_certificate")
        tampered = copy.deepcopy(cert)
        tampered["status"] = "refuted"
        self.assertFalse(verify_certificate_integrity(tampered)["valid"])

"""Tests for zero-execution deterministic CEGIS repair synthesis (forkpoint/repair.py)."""

import copy
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest

from forkpoint.attestation import verify_payload_integrity
from forkpoint.mcp_server import handle_message
from forkpoint.repair import synthesize_repair
from forkpoint.repository import Source


BUGGY_ORDER = '''\
INITIAL_STATE = "draft"
EVENTS = ("submit", "pay", "refund", "reopen")

def transition(state, event):
    if state == "draft" and event == "submit":
        return "pending"
    if state == "pending" and event == "pay":
        return "paid"
    if state == "paid" and event == "refund":
        return "refunded"
    if state == "refunded" and event == "reopen":
        return "paid"
    return state
'''

BUGGY_TIER = '''\
def tier(score):
    if score > 90:
        return "gold"
    return "standard"
'''


class RepairCegisTests(unittest.TestCase):
    def test_synthesizes_unbounded_fixed_point_repair_for_monotonicity_violation(self):
        sources = (Source("svc", "order.py", BUGGY_ORDER),)
        contract = {
            "rules": [
                {"id": "safety", "kind": "always_not_reachable", "path": "order.py",
                 "function": "transition", "forbidden_state": "deleted"},
                {"id": "liveness", "kind": "eventually_reachable", "path": "order.py",
                 "function": "transition", "target_state": "refunded"},
                {"id": "no-reopen-after-refund", "kind": "never_transition", "path": "order.py",
                 "function": "transition", "from_state": "refunded", "to_state": "paid"},
            ]
        }
        cert = synthesize_repair(sources, "f" * 40, "svc", contract).to_dict()
        self.assertEqual(cert["status"], "repaired")
        self.assertEqual(cert["before_violated"], 1)
        self.assertEqual(cert["after_violated"], 0)
        self.assertEqual(cert["after_satisfied"], 3)
        self.assertIn("unbounded_fixed_point", cert["proof_scopes"])
        self.assertIn('-        return "paid"', cert["unified_diff"])
        self.assertIn("+        return state", cert["unified_diff"])
        # Ensure we did NOT break pending -> paid!
        self.assertIn('if state == "pending" and event == "pay":\n        return "paid"', cert["repaired_source"])

        verified = verify_payload_integrity(cert)
        self.assertEqual(verified["kind"], "repair_certificate")
        self.assertTrue(verified["valid"])
        tampered = copy.deepcopy(cert)
        tampered["after_violated"] = 1
        self.assertFalse(verify_payload_integrity(tampered)["valid"])

    def test_synthesizes_boundary_operator_repair_and_mcp_cli_end_to_end(self):
        sources = (Source("svc", "tier.py", BUGGY_TIER),)
        contract = {
            "rules": [
                {"id": "gold-at-90", "kind": "boundary_must_return", "path": "tier.py",
                 "function": "tier", "argument": 90, "expected": "gold"},
            ]
        }
        cert = synthesize_repair(sources, "e" * 40, "svc", contract).to_dict()
        self.assertEqual(cert["status"], "repaired")
        self.assertIn("-    if score > 90:", cert["unified_diff"])
        self.assertIn("+    if score >= 90:", cert["unified_diff"])

        with TemporaryDirectory() as directory:
            root = Path(directory)
            repo = root / "billing"
            repo.mkdir()
            for cmd in (
                ["git", "-C", str(repo), "init", "-q", "-b", "main"],
                ["git", "-C", str(repo), "config", "user.name", "Test"],
                ["git", "-C", str(repo), "config", "user.email", "test@example.invalid"],
            ):
                subprocess.run(cmd, check=True)
            (repo / "tier.py").write_text(BUGGY_TIER, encoding="utf-8")
            subprocess.run(["git", "-C", str(repo), "add", "tier.py"], check=True)
            subprocess.run(["git", "-C", str(repo), "commit", "-qm", "init"], check=True)

            reply = handle_message({
                "jsonrpc": "2.0", "id": 21, "method": "tools/call",
                "params": {"name": "forkpoint_synthesize_repair",
                           "arguments": {"repo_path": str(repo), "contract": contract}},
            }, root)
            payload = json.loads(reply["result"]["content"][0]["text"])
            self.assertEqual(payload["status"], "repaired")
            self.assertIn("+    if score >= 90:", payload["unified_diff"])

            cfile = root / "contract.json"
            cfile.write_text(json.dumps(contract), encoding="utf-8")
            proc = subprocess.run([
                sys.executable, "-m", "forkpoint.repair", str(repo), str(cfile),
                "--authorized-root", str(root),
            ], capture_output=True, text=True)
            self.assertEqual(proc.returncode, 0)
            self.assertEqual(json.loads(proc.stdout)["status"], "repaired")

    def test_multi_violation_cegis_repairs_boundary_and_transition_together(self):
        sources = (
            Source("svc", "tier.py", BUGGY_TIER),
            Source("svc", "order.py", BUGGY_ORDER),
        )
        contract = {
            "rules": [
                {"id": "gold-at-90", "kind": "boundary_must_return", "path": "tier.py",
                 "function": "tier", "argument": 90, "expected": "gold"},
                {"id": "no-reopen-after-refund", "kind": "never_transition", "path": "order.py",
                 "function": "transition", "from_state": "refunded", "to_state": "paid"},
            ]
        }
        cert = synthesize_repair(sources, "d" * 40, "svc", contract).to_dict()
        self.assertEqual(cert["status"], "repaired")
        self.assertEqual(cert["before_violated"], 2)
        self.assertEqual(cert["after_violated"], 0)
        self.assertEqual(cert["after_satisfied"], 2)
        self.assertIn("+    if score >= 90:", cert["unified_diff"])
        self.assertIn("+        return state", cert["unified_diff"])

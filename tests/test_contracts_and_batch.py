"""Tests for zero-execution temporal & behavioral contract model checker (contracts.py) and SARIF FP008."""

import copy
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest

from forkpoint.attestation import verify_payload_integrity
from forkpoint.contracts import check_contract
from forkpoint.mcp_server import handle_message
from forkpoint.repository import Source
from forkpoint.sarif import render_audit_sarif


ORDER_PY = '''\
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

LIMITS_GO = "package limits\nfunc Allow(count int) bool {\n    return count <= 25\n}\n"


class ContractsAndBatchTests(unittest.TestCase):
    def test_temporal_safety_liveness_monotonicity_and_boundary_contracts(self):
        sources = (
            Source("svc", "order.py", ORDER_PY),
            Source("svc", "limits.go", LIMITS_GO),
        )
        contract = {
            "rules": [
                {"id": "R1-safety-ok", "kind": "always_not_reachable", "path": "order.py",
                 "function": "transition", "forbidden_state": "deleted"},
                {"id": "R2-safety-violated", "kind": "always_not_reachable", "path": "order.py",
                 "function": "transition", "forbidden_state": "refunded"},
                {"id": "R3-liveness-ok", "kind": "eventually_reachable", "path": "order.py",
                 "function": "transition", "target_state": "paid"},
                {"id": "R4-liveness-violated", "kind": "eventually_reachable", "path": "order.py",
                 "function": "transition", "target_state": "cancelled"},
                {"id": "R5-monotonicity-violated", "kind": "never_transition", "path": "order.py",
                 "function": "transition", "from_state": "refunded", "to_state": "paid"},
                {"id": "R6-monotonicity-ok", "kind": "never_transition", "path": "order.py",
                 "function": "transition", "from_state": "paid", "to_state": "draft"},
                {"id": "R7-boundary-go-ok", "kind": "boundary_must_return", "path": "limits.go",
                 "function": "Allow", "argument": 25, "expected": True},
                {"id": "R8-trace-ok", "kind": "must_trace", "path": "order.py",
                 "function": "transition", "events": ["submit", "pay"], "expected": "paid"},
                {"id": "R9-no-dead-states", "kind": "no_dead_states", "path": "order.py",
                 "function": "transition"},
            ]
        }
        report = check_contract(sources, "c" * 40, "svc", contract).to_dict()
        self.assertEqual(report["status"], "violated")
        self.assertEqual(report["total_rules"], 9)
        self.assertEqual(report["satisfied"], 6)
        self.assertEqual(report["violated"], 3)
        by_id = {v["rule_id"]: v for v in report["verdicts"]}
        self.assertEqual(by_id["R1-safety-ok"]["status"], "satisfied")
        self.assertEqual(by_id["R2-safety-violated"]["status"], "violated")
        self.assertEqual(by_id["R2-safety-violated"]["witness_events"], ["submit", "pay", "refund"])
        self.assertEqual(by_id["R3-liveness-ok"]["witness_events"], ["submit", "pay"])
        self.assertEqual(by_id["R4-liveness-violated"]["status"], "violated")
        self.assertEqual(by_id["R5-monotonicity-violated"]["status"], "violated")
        self.assertEqual(by_id["R5-monotonicity-violated"]["witness_events"], ["submit", "pay", "refund", "reopen"])
        self.assertEqual(by_id["R6-monotonicity-ok"]["status"], "satisfied")
        self.assertEqual(by_id["R7-boundary-go-ok"]["status"], "satisfied")
        self.assertEqual(by_id["R8-trace-ok"]["status"], "satisfied")
        self.assertEqual(by_id["R9-no-dead-states"]["status"], "satisfied")

        # Tamper-evident SHA-256 verification
        verified = verify_payload_integrity(report)
        self.assertEqual(verified["kind"], "contract_report")
        self.assertTrue(verified["valid"])
        tampered = copy.deepcopy(report)
        tampered["violated"] = 0
        self.assertFalse(verify_payload_integrity(tampered)["valid"])

        # SARIF FP008 emission
        sarif = render_audit_sarif({"contract_violations": [v for v in report["verdicts"] if v["status"] == "violated"]})
        results = sarif["runs"][0]["results"]
        self.assertEqual(len(results), 3)
        self.assertTrue(all(r["ruleId"] == "FP008" and r["level"] == "error" for r in results))

    def test_mcp_check_contract_and_cli_exit_codes(self):
        with TemporaryDirectory() as directory:
            root = Path(directory)
            repo = root / "orders"
            repo.mkdir()
            for cmd in (
                ["git", "-C", str(repo), "init", "-q", "-b", "main"],
                ["git", "-C", str(repo), "config", "user.name", "Test"],
                ["git", "-C", str(repo), "config", "user.email", "test@example.invalid"],
            ):
                subprocess.run(cmd, check=True)
            (repo / "order.py").write_text(ORDER_PY, encoding="utf-8")
            subprocess.run(["git", "-C", str(repo), "add", "order.py"], check=True)
            subprocess.run(["git", "-C", str(repo), "commit", "-qm", "init"], check=True)

            bad_contract = {"rules": [
                {"id": "no-reopen-after-refund", "kind": "never_transition", "path": "order.py",
                 "function": "transition", "from_state": "refunded", "to_state": "paid"},
            ]}
            reply = handle_message({
                "jsonrpc": "2.0", "id": 15, "method": "tools/call",
                "params": {"name": "forkpoint_check_contract",
                           "arguments": {"repo_path": str(repo), "contract": bad_contract}},
            }, root)
            payload = json.loads(reply["result"]["content"][0]["text"])
            self.assertEqual(payload["status"], "violated")
            self.assertEqual(payload["verdicts"][0]["witness_events"], ["submit", "pay", "refund", "reopen"])

            cfile = root / "contract.json"
            cfile.write_text(json.dumps(bad_contract), encoding="utf-8")
            proc = subprocess.run([
                sys.executable, "-m", "forkpoint.contracts", str(repo), str(cfile),
                "--authorized-root", str(root),
            ], capture_output=True, text=True)
            self.assertEqual(proc.returncode, 2)

    def test_unbounded_fixed_point_vs_bounded_depth_and_state_cap_abstention(self):
        # 1. Closed finite FSM (4 reachable states) achieves unbounded fixed-point proof.
        closed_src = (Source("svc", "order.py", ORDER_PY),)
        closed_rep = check_contract(closed_src, "d" * 40, "svc", {"rules": [
            {"id": "safety-fp", "kind": "always_not_reachable", "path": "order.py",
             "function": "transition", "forbidden_state": "deleted"},
            {"id": "mono-fp", "kind": "never_transition", "path": "order.py",
             "function": "transition", "from_state": "paid", "to_state": "draft"},
            {"id": "live-fp", "kind": "eventually_reachable", "path": "order.py",
             "function": "transition", "target_state": "cancelled"},
        ]}).to_dict()
        by_id = {v["rule_id"]: v for v in closed_rep["verdicts"]}
        self.assertEqual(by_id["safety-fp"]["proof_scope"], "unbounded_fixed_point")
        self.assertEqual(by_id["mono-fp"]["proof_scope"], "unbounded_fixed_point")
        self.assertEqual(by_id["live-fp"]["proof_scope"], "unbounded_fixed_point")
        self.assertIn("inductive fixed point", by_id["safety-fp"]["reason"])

        # 2. Growing chain truncated at max_depth=2 honestly reports bounded_depth (not fixed point),
        #    and hitting max_states=2 strictly abstains (incomplete).
        chain_py = '''\
INITIAL_STATE = "s0"
EVENTS = ("next",)

def step(state, event):
    if state == "s0":
        return "s1"
    if state == "s1":
        return "s2"
    if state == "s2":
        return "s3"
    return state
'''
        chain_src = (Source("svc", "chain.py", chain_py),)
        bounded_rep = check_contract(chain_src, "d" * 40, "svc", {"rules": [
            {"id": "depth-truncated", "kind": "always_not_reachable", "path": "chain.py",
             "function": "step", "forbidden_state": "s3", "max_depth": 2},
            {"id": "state-capped", "kind": "always_not_reachable", "path": "chain.py",
             "function": "step", "forbidden_state": "s9", "max_depth": 6, "max_states": 2},
        ]}).to_dict()
        b_id = {v["rule_id"]: v for v in bounded_rep["verdicts"]}
        self.assertEqual(b_id["depth-truncated"]["status"], "satisfied")
        self.assertEqual(b_id["depth-truncated"]["proof_scope"], "bounded_depth")
        self.assertEqual(b_id["state-capped"]["status"], "abstained")
        self.assertEqual(b_id["state-capped"]["proof_scope"], "incomplete")

    def test_audit_cli_contracts_sarif_fp008_html_and_fail_on_contracts(self):
        from forkpoint.audit import audit_repository, render_audit_html

        with TemporaryDirectory() as directory:
            root = Path(directory)
            repo = root / "orders"
            repo.mkdir()
            for cmd in (
                ["git", "-C", str(repo), "init", "-q", "-b", "main"],
                ["git", "-C", str(repo), "config", "user.name", "Test"],
                ["git", "-C", str(repo), "config", "user.email", "test@example.invalid"],
            ):
                subprocess.run(cmd, check=True)
            (repo / "order.py").write_text(ORDER_PY, encoding="utf-8")
            subprocess.run(["git", "-C", str(repo), "add", "order.py"], check=True)
            subprocess.run(["git", "-C", str(repo), "commit", "-qm", "init"], check=True)

            bad_contract = {"rules": [
                {"id": "no-reopen-after-refund", "kind": "never_transition", "path": "order.py",
                 "function": "transition", "from_state": "refunded", "to_state": "paid"},
            ]}
            report = audit_repository(repo, authorized_root=root, contract=bad_contract)
            self.assertEqual(report["summary"]["contract_violations"], 1)
            sarif = render_audit_sarif(report)
            self.assertTrue(any(r["ruleId"] == "FP008" for r in sarif["runs"][0]["results"]))
            self.assertIn("Contract Violation", render_audit_html(report))

            cfile = root / "contract.json"
            cfile.write_text(json.dumps(bad_contract), encoding="utf-8")
            proc = subprocess.run([
                sys.executable, "-m", "forkpoint.audit", str(repo),
                "--authorized-root", str(root), "--contracts", str(cfile),
                "--fail-on", "contracts",
            ], capture_output=True, text=True)
            self.assertEqual(proc.returncode, 2)

    def test_exact_diameter_fsm_proves_unbounded_fixed_point(self):
        # 3 states (s0 -> s1 -> s2 -> s2) has diameter exactly 2; with max_depth=2
        # checking frontier edges proves no unseen state exists (unbounded_fixed_point).
        exact_py = '''\
INITIAL_STATE = "s0"
EVENTS = ("next",)

def step(state, event):
    if state == "s0":
        return "s1"
    if state == "s1":
        return "s2"
    return "s2"
'''
        rep = check_contract((Source("svc", "exact.py", exact_py),), "e" * 40, "svc", {"rules": [
            {"id": "exact-diameter", "kind": "always_not_reachable", "path": "exact.py",
             "function": "step", "forbidden_state": "s9", "max_depth": 2},
        ]}).to_dict()
        verdict = rep["verdicts"][0]
        self.assertEqual(verdict["status"], "satisfied")
        self.assertEqual(verdict["proof_scope"], "unbounded_fixed_point")

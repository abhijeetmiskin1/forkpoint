"""Tests for zero-execution pre-commit patch equivalence firewall (patch_gate) and changed-paths optimization."""

import copy
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest

from forkpoint.attestation import verify_payload_integrity
from forkpoint.mcp_server import handle_message
from forkpoint.patch_gate import verify_patch
from forkpoint.repository import Source, first_parent_changed_paths


BASE_ROUTER = '''\
INITIAL_STATE = "open"
EVENTS = ("close", "reset")

def transition(state, event):
    if event == "close":
        return "closed"
    if event == "reset":
        return "open"
    return state
'''

EQUIV_ROUTER = '''\
INITIAL_STATE = "open"
EVENTS = ("close", "reset")

def transition(state, event):
    if event == "reset":
        return "open"
    if event == "close":
        return "closed"
    return state
'''

DIVERGENT_ROUTER = '''\
INITIAL_STATE = "open"
EVENTS = ("close", "reset")

def transition(state, event):
    if event == "close":
        return "closed"
    if event == "reset":
        return "archived"
    if state == "orphan":
        return "deleted"
    return state
'''

BASE_GO = "package limits\nfunc Allow(count int) bool {\n    return count <= 25\n}\n"
SHIFTED_GO = "package limits\nfunc Allow(count int) bool {\n    return count < 25\n}\n"
EVADED_GO = 'package limits\nimport "unsafe"\nfunc Allow(count int) bool {\n    return count <= 25\n}\n'


class PatchGateAndPerfTests(unittest.TestCase):
    def test_equivalent_patch_emits_sealed_certificate(self):
        cert = verify_patch(Source("svc", "router.py", BASE_ROUTER), EQUIV_ROUTER, "a" * 40).to_dict()
        self.assertEqual(cert["status"], "equivalent")
        self.assertIn("transition", cert["equivalent_functions"])
        self.assertEqual(cert["stateful_divergences"], [])
        self.assertEqual(cert["invariant_regressions"], [])
        verified = verify_payload_integrity(cert)
        self.assertEqual(verified["kind"], "patch_certificate")
        self.assertTrue(verified["valid"])
        tampered = copy.deepcopy(cert)
        tampered["status"] = "divergent"
        self.assertFalse(verify_payload_integrity(tampered)["valid"])

    def test_divergent_stateful_patch_reports_counterexample_and_new_dead_states(self):
        cert = verify_patch(Source("svc", "router.py", BASE_ROUTER), DIVERGENT_ROUTER, "a" * 40).to_dict()
        self.assertEqual(cert["status"], "divergent")
        self.assertEqual(len(cert["stateful_divergences"]), 1)
        self.assertEqual(cert["stateful_divergences"][0]["events"], ["reset"])
        self.assertEqual(cert["stateful_divergences"][0]["baseline_trace"], ["open"])
        self.assertEqual(cert["stateful_divergences"][0]["candidate_trace"], ["archived"])
        self.assertTrue(any(r["kind"] == "new_dead_states" for r in cert["invariant_regressions"]))

    def test_polyglot_boundary_shift_and_static_faithfulness_evasion(self):
        shifted = verify_patch(Source("svc", "limits.go", BASE_GO), SHIFTED_GO, "b" * 40).to_dict()
        self.assertEqual(shifted["status"], "divergent")
        self.assertEqual(shifted["boundary_divergences"][0]["diverging_input"], 25)
        self.assertEqual(shifted["boundary_divergences"][0]["baseline_expected"], True)
        self.assertEqual(shifted["boundary_divergences"][0]["candidate_expected"], False)

        evaded = verify_patch(Source("svc", "limits.go", BASE_GO), EVADED_GO, "b" * 40).to_dict()
        self.assertEqual(evaded["status"], "verification_evasion")
        self.assertEqual(evaded["faithfulness_warnings"][0]["kind"], "boundary_witness_evaded")

    def test_mcp_verify_patch_cli_and_first_parent_changed_paths(self):
        with TemporaryDirectory() as directory:
            root = Path(directory)
            repo = root / "svc"
            repo.mkdir()
            for cmd in (
                ["git", "-C", str(repo), "init", "-q", "-b", "main"],
                ["git", "-C", str(repo), "config", "user.name", "Test"],
                ["git", "-C", str(repo), "config", "user.email", "test@example.invalid"],
            ):
                subprocess.run(cmd, check=True)
            (repo / "router.py").write_text(BASE_ROUTER, encoding="utf-8")
            (repo / "limits.go").write_text(BASE_GO, encoding="utf-8")
            subprocess.run(["git", "-C", str(repo), "add", "."], check=True)
            subprocess.run(["git", "-C", str(repo), "commit", "-qm", "v1"], check=True)

            # Second commit modifies only router.py, leaving limits.go untouched.
            (repo / "router.py").write_text(EQUIV_ROUTER, encoding="utf-8")
            subprocess.run(["git", "-C", str(repo), "add", "router.py"], check=True)
            subprocess.run(["git", "-C", str(repo), "commit", "-qm", "v2"], check=True)

            changed = first_parent_changed_paths({"name": "svc", "path": str(repo)}, authorized_root=root)
            self.assertIsNotNone(changed)
            self.assertEqual(changed[2], frozenset({"router.py"}))

            # MCP forkpoint_verify_patch rejects shifted Go patch with exact counterexample.
            reply = handle_message({
                "jsonrpc": "2.0", "id": 7, "method": "tools/call",
                "params": {
                    "name": "forkpoint_verify_patch",
                    "arguments": {
                        "repo_path": str(repo),
                        "source_path": "limits.go",
                        "candidate_text": SHIFTED_GO,
                    },
                },
            }, root)
            payload = json.loads(reply["result"]["content"][0]["text"])
            self.assertEqual(payload["status"], "divergent")
            self.assertEqual(payload["boundary_divergences"][0]["diverging_input"], 25)

            # CLI exits 2 on divergent patch, 0 on equivalent patch
            cand_bad = root / "cand_bad.go"
            cand_bad.write_text(SHIFTED_GO, encoding="utf-8")
            proc_bad = subprocess.run([
                sys.executable, "-m", "forkpoint.patch_gate", str(repo),
                "limits.go", str(cand_bad), "--authorized-root", str(root),
            ], capture_output=True, text=True)
            self.assertEqual(proc_bad.returncode, 2)

            cand_ok = root / "cand_ok.py"
            cand_ok.write_text(BASE_ROUTER, encoding="utf-8")
            proc_ok = subprocess.run([
                sys.executable, "-m", "forkpoint.patch_gate", str(repo),
                "router.py", str(cand_ok), "--authorized-root", str(root),
            ], capture_output=True, text=True)
            self.assertEqual(proc_ok.returncode, 0)

    def test_unequal_threshold_boundary_divergence_exact_values(self):
        base = Source("svc", "limits.go", "package limits\nfunc Allow(count int) bool {\n    return count >= 10\n}\n")
        cand = "package limits\nfunc Allow(count int) bool {\n    return count > 20\n}\n"
        cert = verify_patch(base, cand, "c" * 40).to_dict()
        self.assertEqual(cert["status"], "divergent")
        div = cert["boundary_divergences"][0]
        self.assertEqual(div["diverging_input"], 10)
        self.assertEqual(div["baseline_expected"], True)
        self.assertEqual(div["candidate_expected"], False)

"""Tests for full-repo behavioral audit, interactive HTML dashboard, and MCP JSON-RPC server."""

import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest

from forkpoint.audit import audit_repository, render_audit_html
from forkpoint.mcp_server import handle_message


V1_ROUTER = '''\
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

V2_ROUTER = V1_ROUTER.replace('"processing"', '"active"')

COMPOSED = """\
def limit_ok(n):
    return n <= 5

def admit(n):
    return "allow" if limit_ok(n + 1) else "deny"
"""

TS_GUARD = """\
export function checkQuota(count: number): boolean {
    return count <= 10;
}
"""


class AuditAndMcpTests(unittest.TestCase):
    def setUp(self):
        directory = TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)
        self.repo = self.root / "service"
        self.repo.mkdir()
        for cmd in (
            ["git", "-C", str(self.repo), "init", "-q", "-b", "main"],
            ["git", "-C", str(self.repo), "config", "user.name", "Test"],
            ["git", "-C", str(self.repo), "config", "user.email", "test@example.invalid"],
        ):
            subprocess.run(cmd, check=True)
        (self.repo / "router.py").write_text(V1_ROUTER, encoding="utf-8")
        (self.repo / "admit.py").write_text(COMPOSED, encoding="utf-8")
        (self.repo / "quota.ts").write_text(TS_GUARD, encoding="utf-8")
        subprocess.run(["git", "-C", str(self.repo), "add", "."], check=True)
        subprocess.run(["git", "-C", str(self.repo), "commit", "-qm", "v1"], check=True)

        # Second commit introduces a behavioral change in router.py
        (self.repo / "router.py").write_text(V2_ROUTER, encoding="utf-8")
        subprocess.run(["git", "-C", str(self.repo), "add", "router.py"], check=True)
        subprocess.run(["git", "-C", str(self.repo), "commit", "-qm", "v2"], check=True)

    def test_full_audit_and_offline_html_dashboard(self):
        report = audit_repository(self.repo, authorized_root=self.root)
        self.assertEqual(report["status"], "audited")
        self.assertEqual(len(report["audit_sha256"]), 64)
        summary = report["summary"]
        self.assertGreaterEqual(summary["boundary_witnesses"], 2)  # Python + TypeScript
        self.assertGreaterEqual(summary["stateful_witnesses"], 1)
        self.assertGreaterEqual(summary["composed_witnesses"], 1)
        self.assertEqual(summary["idempotence_counterexamples"], 1)
        self.assertEqual(summary["historical_regressions"], 1)
        self.assertIn("router.py", report["exported_tests"])

        html_doc = render_audit_html(report)
        self.assertIn("Forkpoint Behavioral Audit: service", html_doc)
        self.assertIn("Commit Regression", html_doc)
        self.assertIn("Cross-Function Composition", html_doc)
        self.assertIn("Idempotence Counterexample", html_doc)
        self.assertIn("TypeScript Boundary", html_doc)

    def test_mcp_server_initialize_list_and_tool_calls(self):
        init = handle_message({"jsonrpc": "2.0", "id": 1, "method": "initialize"}, self.root)
        self.assertEqual(init["result"]["serverInfo"]["name"], "forkpoint-verifier")

        listed = handle_message({"jsonrpc": "2.0", "id": 2, "method": "tools/list"}, self.root)
        tool_names = {t["name"] for t in listed["result"]["tools"]}
        self.assertEqual(
            tool_names,
            {
                "forkpoint_audit_repo", "forkpoint_verify_claim",
                "forkpoint_export_tests", "forkpoint_diff_history",
                "forkpoint_export_selfplay", "forkpoint_verify_integrity",
                "forkpoint_verify_patch", "forkpoint_check_contract",
                "forkpoint_synthesize_repair",
            },
        )

        # Verify claim via MCP stdio subprocess end-to-end
        requests = [
            {"jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": {
                "name": "forkpoint_verify_claim",
                "arguments": {
                    "repo_path": str(self.repo), "source_path": "router.py",
                    "function": "transition", "claim_kind": "state_trace",
                    "events": ["close", "tick"], "claimed_output": "active",
                },
            }},
            {"jsonrpc": "2.0", "id": 2, "method": "tools/call", "params": {
                "name": "forkpoint_diff_history",
                "arguments": {"repo_path": str(self.repo), "source_path": "router.py"},
            }},
        ]
        completed = subprocess.run(
            [sys.executable, "-m", "forkpoint.mcp_server", "--authorized-root", str(self.root)],
            input="\n".join(json.dumps(r) for r in requests) + "\n",
            capture_output=True, text=True, check=True, timeout=10,
        )
        replies = [json.loads(line) for line in completed.stdout.splitlines()]
        self.assertEqual(len(replies), 2)
        claim_payload = json.loads(replies[0]["result"]["content"][0]["text"])
        self.assertEqual(claim_payload["status"], "verified")
        self.assertEqual(claim_payload["expected"], "active")

        diff_payload = json.loads(replies[1]["result"]["content"][0]["text"])
        self.assertEqual(diff_payload["status"], "analyzed")
        self.assertEqual(diff_payload["findings"][0]["status"], "changed")
        self.assertEqual(diff_payload["findings"][0]["events"], ["close", "tick"])

"""Tests for Shannon EIG, metamorphic invariants (commutativity/reachability), and SEQ/SINQ self-play."""

import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest

from forkpoint.frontier import Prediction, expected_information_gain
from forkpoint.invariants import transition_commutativity, transition_reachability
from forkpoint.mcp_server import handle_message
from forkpoint.repository import Source
from forkpoint.selfplay import synthesize_selfplay_pairs
from forkpoint.semantics import Hypothesis


REVISION = "d" * 40

ROUTER_WITH_DEAD_STATE = '''\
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

HYSTERESIS = '''\
INITIAL_STATE = "socket"

def route(state, size):
    if size >= 4096:
        return "shared"
    if size <= 1024:
        return "socket"
    return state
'''


class FrontierEigAndSelfplayTests(unittest.TestCase):
    def test_exact_shannon_expected_information_gain_bits(self):
        active = (Hypothesis.RETAIN_STATE, Hypothesis.RESET_ON_FALLTHROUGH, Hypothesis.INITIAL_STATE_GUARDS)
        three_way = (
            Prediction(Hypothesis.RETAIN_STATE, "a"),
            Prediction(Hypothesis.RESET_ON_FALLTHROUGH, "b"),
            Prediction(Hypothesis.INITIAL_STATE_GUARDS, "c"),
        )
        two_way = (
            Prediction(Hypothesis.RETAIN_STATE, "a"),
            Prediction(Hypothesis.RESET_ON_FALLTHROUGH, "b"),
            Prediction(Hypothesis.INITIAL_STATE_GUARDS, "b"),
        )
        same = (
            Prediction(Hypothesis.RETAIN_STATE, "a"),
            Prediction(Hypothesis.RESET_ON_FALLTHROUGH, "a"),
        )
        self.assertAlmostEqual(expected_information_gain(three_way, active), 1.584963, places=5)
        self.assertAlmostEqual(expected_information_gain(two_way, active), 0.918296, places=5)
        self.assertEqual(expected_information_gain(same, active), 0.0)

    def test_commutativity_and_dead_state_reachability(self):
        src = Source("svc", "router.py", ROUTER_WITH_DEAD_STATE)
        comm, = transition_commutativity(src, REVISION)
        self.assertEqual(comm.status, "counterexample")
        self.assertEqual(comm.order_ab, ("close", "tick"))
        self.assertEqual(comm.order_ba, ("tick", "close"))
        self.assertNotEqual(comm.trace_ab[-1], comm.trace_ba[-1])

        reach, = transition_reachability(src, REVISION)
        self.assertEqual(reach.status, "dead_states_detected")
        self.assertIn("deleted", reach.unreachable_declared_states)
        self.assertIn("processing", reach.reachable_states)

    def test_selfplay_synthesizes_seq_and_sinq_pairs_and_mcp_export(self):
        src_hyst = Source("svc", "hyst.py", HYSTERESIS)
        pairs_hyst = synthesize_selfplay_pairs(src_hyst, REVISION)
        kinds_hyst = {p["task_type"] for p in pairs_hyst}
        self.assertIn("sinq_stateful", kinds_hyst)
        self.assertIn("seq_threshold_equivalence", kinds_hyst)
        for item in pairs_hyst:
            self.assertEqual(len(item["pair_sha256"]), 64)

        src_dead = Source("svc", "router.py", ROUTER_WITH_DEAD_STATE)
        pairs_dead = synthesize_selfplay_pairs(src_dead, REVISION)
        kinds_dead = {p["task_type"] for p in pairs_dead}
        self.assertTrue({"sinq_idempotence", "sinq_commutativity", "sinq_reachability"} <= kinds_dead)

        with TemporaryDirectory() as directory:
            root = Path(directory)
            repo = root / "bench"
            repo.mkdir()
            for cmd in (
                ["git", "-C", str(repo), "init", "-q", "-b", "main"],
                ["git", "-C", str(repo), "config", "user.name", "Test"],
                ["git", "-C", str(repo), "config", "user.email", "test@example.invalid"],
            ):
                subprocess.run(cmd, check=True)
            (repo / "hyst.py").write_text(HYSTERESIS, encoding="utf-8")
            (repo / "router.py").write_text(ROUTER_WITH_DEAD_STATE, encoding="utf-8")
            subprocess.run(["git", "-C", str(repo), "add", "."], check=True)
            subprocess.run(["git", "-C", str(repo), "commit", "-qm", "init"], check=True)

            # Test CLI JSONL export
            out = subprocess.check_output([
                sys.executable, "-m", "forkpoint.selfplay", str(repo),
                "--authorized-root", str(root),
            ], text=True)
            records = [json.loads(line) for line in out.strip().splitlines()]
            self.assertGreaterEqual(len(records), 5)

            # Test MCP tool
            reply = handle_message({
                "jsonrpc": "2.0", "id": 7, "method": "tools/call",
                "params": {"name": "forkpoint_export_selfplay", "arguments": {"repo_path": str(repo)}},
            }, root)
            payload = json.loads(reply["result"]["content"][0]["text"])
            self.assertEqual(payload["status"], "exported")
            self.assertEqual(payload["count"], len(records))

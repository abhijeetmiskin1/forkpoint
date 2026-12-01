"""Independent end-to-end checks for integration and defensive behavior."""
from itertools import permutations
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest

from forkpoint import Forkpoint
from forkpoint.repository import Source
from forkpoint.stateful import SearchLimits, shortest_distinguishing, stateful_witnesses
from benchmarks.stateful_cases import DEVELOPMENT, HOLDOUT, UNSUPPORTED_SOURCE
from benchmarks.stateful_witness import run_case


class WitnessAcceptance(unittest.TestCase):
    def test_development_and_holdout_traces_match_independent_tables(self):
        for case in (DEVELOPMENT, HOLDOUT):
            with self.subTest(family=case.name):
                outcome = run_case(case, stateful_witnesses, repeats=2)
                self.assertEqual(outcome["adw"]["audited_witnesses"], 1)
                self.assertEqual(outcome["adw"]["witnesses_passing_audit"], 1)
                self.assertTrue(outcome["adw"]["stable_over_repeats"])

    def test_unmodeled_dependency_and_small_depth_abstain(self):
        source = Source("unknown", "external.py", UNSUPPORTED_SOURCE)
        self.assertEqual(stateful_witnesses(source, "synthetic"), [])
        pickup = Source(HOLDOUT.name, "parcel_pickup.py", HOLDOUT.source)
        self.assertEqual(stateful_witnesses(pickup, "synthetic", limits=SearchLimits(max_depth=1)), [])

    def test_rebound_source_declarations_abstain(self):
        for edit in ('INITIAL_STATE += "late"', 'EVENTS[0] = "cancel"',
                     'locker_result = other_function'):
            with self.subTest(edit=edit):
                source = Source(HOLDOUT.name, "pickup.py", HOLDOUT.source + "\n" + edit)
                self.assertEqual(stateful_witnesses(source, "synthetic"), [])

    def test_pair_budget_reports_budget_without_a_guessed_witness(self):
        def reference(state, event):
            return (state + 1) % 3

        def alternative(state, event):
            return state + 1

        result = shortest_distinguishing(
            0, ("tick",), reference, alternative, SearchLimits(max_steps=2))
        self.assertEqual(result.status, "budget")
        self.assertEqual(result.events, ())
        self.assertEqual(result.evaluated_steps, 2)


class ProtocolAcceptance(unittest.TestCase):
    def test_new_interview_resets_answer_and_question_state(self):
        with TemporaryDirectory() as directory:
            root = Path(directory)
            resume = root / "resume.txt"
            resume.write_text("Projects\nA spreadsheet\n", encoding="utf-8")
            job = root / "job.md"
            job.write_text("Requirements\n- Python\n", encoding="utf-8")
            system = Forkpoint()
            start = {"resume": {"text_path": str(resume)}, "repos": [],
                     "job_description": {"path": str(job)}, "build_results": [],
                     "mode": "copilot"}
            system.start(**start)
            self.assertIsNone(system.suggest()["question"])
            system.asked("What does the spreadsheet calculate?")
            system.record("Isolated phrase from the first session only.")
            self.assertTrue(system.notes()["unclear"])

            system.start(**start)
            self.assertEqual(system.notes(), {"verified": [], "contradicted": [], "unclear": []})
            self.assertEqual(system.report()["verdict"], "Inconclusive")
            self.assertIsNone(system.report()["skills"]["understanding"]["level"])
            self.assertNotIn("Isolated phrase", json.dumps(system.report()))

    def test_rank_is_standalone_and_invariant_across_report_order(self):
        paired_evidence = [
            {"type": "answer", "turn": 1, "quote": "The conversion retains both fields."},
            {"type": "code", "repo": "conversion", "path": "importer.py",
             "start_line": 21, "end_line": 24},
        ]
        reports = [
            {"candidate": identifier, "report": {
                "verdict": verdict,
                "evidence": paired_evidence if verdict == "Author" else [],
                "job_fit": [{"requirement": "Python", "level": level,
                             "evidence": paired_evidence if level is not None else []}],
            }}
            for identifier, level, verdict in (
                ("fixture-a", 2, "Author"), ("fixture-b", None, "Inconclusive"),
                ("fixture-c", 2, "Inconclusive"), ("fixture-d", None, "Inconclusive"),
            )
        ]
        with TemporaryDirectory() as directory:
            job_path = Path(directory) / "job.md"
            job_path.write_text("Requirements\n- Python\n", encoding="utf-8")
            job = {"path": str(job_path)}
            expected = Forkpoint().rank(job, reports)
            for permutation in permutations(reports):
                self.assertEqual(Forkpoint().rank(job, list(permutation)), expected)
            self.assertEqual(len(expected["ranking"]), 4)

    def test_malformed_wire_message_does_not_block_standalone_rank(self):
        with TemporaryDirectory() as directory:
            job_path = Path(directory) / "job.md"
            job_path.write_text("Requirements\n- Python\n", encoding="utf-8")
            rank = {"method": "rank", "params": {
                "job_description": {"path": str(job_path)}, "reports": [],
            }}
            completed = subprocess.run(
                [sys.executable, "-m", "forkpoint"],
                input=("{malformed-json}\n"
                       + json.dumps({"method": "rank", "params": {"private-marker": "sensitive-value"}})
                       + "\n" + json.dumps(rank) + "\n"),
                capture_output=True, text=True, check=True, timeout=5,
            )
        messages = [json.loads(line) for line in completed.stdout.splitlines()]
        self.assertEqual(len(messages), 3)
        self.assertIn("error", messages[0])
        self.assertIn("error", messages[1])
        self.assertEqual(messages[2], {"result": {"ranking": []}})
        self.assertNotIn("private-marker", completed.stderr)
        self.assertNotIn("sensitive-value", completed.stderr)

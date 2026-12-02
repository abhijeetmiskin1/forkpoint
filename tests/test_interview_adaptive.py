import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from benchmarks.stateful_cases import DEVELOPMENT, UNSUPPORTED_SOURCE
from forkpoint import Forkpoint
from forkpoint.assessment import rank_reports, trace_requirement
from forkpoint.claims import outcome
from forkpoint.evidence import EvidenceLedger


class AdaptiveInterviewTest(unittest.TestCase):
    def open(self, source=DEVELOPMENT.source, identity=""):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        root = Path(directory.name)
        repo = root / "router"
        repo.mkdir()
        subprocess.run(["git", "init", "-q", "-b", "main", repo], check=True)
        (repo / "router.py").write_text(source)
        subprocess.run(["git", "-C", repo, "add", "."], check=True)
        subprocess.run(
            ["git", "-C", repo, "-c", "user.name=Fixture", "-c", "user.email=fixture@example.test",
             "-c", "commit.gpgsign=false", "-c", "core.hooksPath=/dev/null", "commit", "-qm", "Add fixture"],
            check=True,
        )
        resume = root / "resume.txt"
        resume.write_text(identity + "PROJECTS\nRouter\nhttps://example.org/router\n"
                          "- Defines a function next_route.\n")
        job = root / "job.md"
        job.write_text("## Requirements\n- Trace state transitions in small software components.\n"
                       "- Implement a routing system.\n- Trace state machines in C++.\n")
        system = Forkpoint()
        system.start(
            {"text_path": str(resume)}, [{"name": "router", "url": "https://example.org/router", "path": str(repo)}],
            {"path": str(job)}, [], "ai_only",
        )
        return system

    def answer(self, system, answer, question=None):
        question = question or system.suggest()["question"]
        system.asked(question)
        return system.record(answer)

    def test_policy_answers_choose_different_experiments(self):
        system = self.open()
        other = self.open()
        opening = system.suggest()["question"]
        self.assertIn("a path that returns an existing state", opening)
        retained = self.answer(system, "The state stays the same.")
        reset = self.answer(other, "It resets to the initial state.")
        self.assertIn("single event", retained["follow_up"])
        self.assertIn("in order", reset["follow_up"])
        self.assertNotEqual(retained["follow_up"], reset["follow_up"])
        self.answer(system, "wire")
        result = self.answer(system, "The final state is relay.")
        self.assertIn("matches", result["assessment"])
        report = system.report()
        self.assertEqual(report["skills"]["understanding"]["level"], 2)
        self.assertEqual([fit["level"] for fit in report["job_fit"]], [2, None, None])
        self.assertEqual(report["verdict"], "Inconclusive")

    def test_counterfactual_grades_an_equivalent_alternative_and_replays_wrong_proposal(self):
        for proposal, verified in (("signal > 7", True), ("signal >= 7", False)):
            with self.subTest(proposal=proposal):
                system = self.open()
                case = next(prompt for prompt in system.bank if prompt.stage == "counterfactual")
                self.assertEqual((case.witness.expected, case.witness.alternative), ("wire", "relay"))
                first = self.answer(system, "wire", case.question)
                self.assertIn("different integer comparison", first["follow_up"])
                outcome = self.answer(system, proposal)
                if verified:
                    self.assertEqual(system.report()["skills"]["design_reasoning"]["level"], 4)
                    self.assertEqual(system.experimental_status()["counterfactuals"][-1]["adaptation_status"],
                                     "agrees_in_bounds")
                else:
                    self.assertIsNone(system.report()["skills"]["design_reasoning"]["level"])
                    self.assertIn("required comparison", outcome["follow_up"])
                    self.assertEqual(system.experimental_status()["counterfactuals"][-1]["counterexample_events"], [7])

    def test_contribution_scope_cites_code_and_does_not_assign_authorship(self):
        system = self.open()
        prompt = next(item for item in system.bank if item.stage == "contribution")
        feedback = self.answer(system, "I wrote tests for next_route.", prompt.question)
        self.assertIn("claimed testing contribution", feedback["assessment"])
        self.assertIn("code", {ref["type"] for ref in feedback["evidence"]})
        self.assertEqual(system.experimental_status()["contribution_scopes"][0]["entity"], "next_route")
        self.assertEqual(system.report()["verdict"], "Inconclusive")

    def test_name_school_and_wording_substitution_preserve_technical_assessment(self):
        systems = (self.open(identity="Alex Doe\nEDUCATION\nNorth College\n"),
                   self.open(identity="Riya Shah\nEDUCATION\nSouth Institute\n"))
        self.assertEqual(systems[0].suggest(), systems[1].suggest())
        for system, wording in zip(systems, ("It retains the current state.",
                                            "Preserves whatever route was chosen previously.")):
            self.answer(system, wording)
            self.answer(system, "wire")
            self.answer(system, "relay")
        for section in ("understanding", "ownership"):
            levels = [system.report()["skills"][section]["level"] for system in systems]
            self.assertEqual(levels, [2, 2] if section == "understanding" else [None, None])

    def test_override_binds_unique_atom_even_with_two_matching_hypotheses(self):
        source = """INITIAL_STATE = 0
EVENTS = ('arm', 'trigger')

def choose(state, event):
    if event == 'arm':
        return 1
    if event == 'trigger' and state != 0:
        return state
    return 0
"""
        system = self.open(source)
        self.assertEqual(len([prompt for prompt in system.bank if prompt.stage == "sequence"]), 2)
        result = self.answer(system, "1", 'What state does choose return from 0 after ["arm","trigger"]?')
        self.assertIn("matches the returned state", result["assessment"])
        self.assertEqual(len(system.notes()["verified"]), 1)

    def test_ambiguous_keeps_alternatives_and_unsupported_abstains(self):
        system = self.open()
        result = self.answer(system, "Either the current state or the initial state.")
        self.assertIn("uncertain", result["assessment"])
        self.assertIn("in order", result["follow_up"])
        self.assertEqual(system.notes()["contradicted"], [])
        self.assertEqual(next(iter(system.state.compatible.values())), ("retain", "reset"))
        unsupported = self.open(UNSUPPORTED_SOURCE)
        self.assertFalse(any(prompt.witness for prompt in unsupported.bank))

    def test_ledger_rejects_forged_lines_and_previous_answer_as_current(self):
        system = self.open()
        citation = system.suggest()["evidence"][0]
        ledger = EvidenceLedger(system.projects)
        ledger.capture(1, "wire")
        proposition = outcome("wire", "test", "wire", "relay", sequence=True)
        forged = dict(citation, path="../outside.py")
        self.assertEqual(ledger.add(1, "g", "verified", proposition, (forged,)).status, "unclear")
        ledger.capture(2, "relay")
        prior = {"type": "answer", "turn": 1, "quote": "wire"}
        self.assertEqual(ledger.add(2, "g", "verified", proposition, (citation, prior)).status, "unclear")

    def test_repeated_suggestion_and_failed_restart_are_session_local(self):
        system = self.open()
        self.assertEqual(system.suggest(), system.suggest())
        self.answer(system, "The current state.")
        self.assertTrue(system.notes()["verified"])
        with self.assertRaises(KeyError):
            system.start({}, [], {"path": "/unavailable/job.md"}, [], "ai_only")
        self.assertEqual(system.notes(), {"verified": [], "contradicted": [], "unclear": []})
        self.assertIsNone(system.suggest()["question"])


class AssessmentPolicyTest(unittest.TestCase):
    def test_wire_failed_restart_clears_the_previous_session(self):
        messages = [
            {"method": "start", "params": {
                "resume": {"text_path": "/unavailable/resume.txt"}, "repos": [],
                "job_description": {"path": "/unavailable/job.md"}, "build_results": [],
                "mode": "copilot",
            }},
            {"method": "asked", "params": {"question": "What changed?"}},
            {"method": "record", "params": {"candidate_answer": "Previous private answer."}},
            {"method": "notes", "params": {}},
            {"method": "start", "params": {}},
            {"method": "notes", "params": {}},
        ]
        process = subprocess.run(
            [sys.executable, "-m", "forkpoint"], text=True, capture_output=True,
            input="".join(json.dumps(item) + "\n" for item in messages), check=True,
        )
        replies = [json.loads(line) for line in process.stdout.splitlines()]
        self.assertTrue(replies[3]["result"]["unclear"])
        self.assertIn("error", replies[4])
        self.assertEqual(replies[5]["result"], {"verified": [], "contradicted": [], "unclear": []})
        self.assertNotIn("Previous private answer", process.stderr)

    def test_typed_outcomes_paraphrases_and_scope(self):
        null = outcome("None", "test", None, "None", sequence=True)
        word = outcome('"None"', "test", None, "None", sequence=True)
        self.assertIsNone(null.interpretations[0])
        self.assertEqual(word.interpretations, ("None",))
        for answer in ("No", "It doesn't run.", "The branch is not taken."):
            observed = outcome(answer, "test", False, True, branch=True)
            self.assertEqual(observed.interpretations, (False,))
            self.assertIn(observed.quote, answer)
        self.assertFalse(trace_requirement("Trace control flow in Go.", False))
        self.assertFalse(trace_requirement("Trace control flow in C++.", False))
        self.assertTrue(trace_requirement("Trace control flow in Python.", False))

    def test_duplicate_conflicting_reports_abstain_and_use_one_id(self):
        requirement = "Trace state transitions."
        quote = f"- {requirement}"
        evidence = [{"type": "code"}, {"type": "answer"}, {"type": "job_description", "quote": quote}]
        def report(candidate, level):
            return {"candidate": candidate, "report": {
                "verdict": "Inconclusive", "evidence": [],
                "job_fit": [{"requirement": requirement, "level": level, "evidence": evidence}],
            }}
        reports = [report("b", 2), report("b", 2), report("c", 4), report("c", 2)]
        result = rank_reports(reports, [(requirement, quote)])
        self.assertEqual(result, rank_reports(list(reversed(reports)), [(requirement, quote)]))
        self.assertEqual([item["candidate"] for item in result["ranking"]], ["b", "c"])
        self.assertIn("Conflicting", result["ranking"][1]["reason"])


if __name__ == "__main__":
    unittest.main()

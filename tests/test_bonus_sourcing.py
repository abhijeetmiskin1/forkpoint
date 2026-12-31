"""Offline tests for the isolated IICPC +10 bonus candidate sourcing pipeline."""

import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from bonus_sourcing.sourcing import (
    evaluate_candidates,
    extract_requirements,
    run_sourcing_pipeline,
)


class TestBonusSourcingPipeline(unittest.TestCase):
    def test_rejects_overly_vague_job_description(self):
        vague = extract_requirements("Looking for a rockstar 10x ninja engineer with great vibes.")
        self.assertEqual(vague.status, "rejected_vague")
        self.assertIsNotNone(vague.rejection_reason)

        out = run_sourcing_pipeline("Need a great coder ASAP", online=False)
        self.assertEqual(out["status"], "rejected_vague")
        self.assertEqual(out["ranking"], [])

    def test_extracts_concrete_requirements(self):
        jd = "Seeking a Senior Python & Rust engineer experienced in static analysis, formal verification, and testing."
        spec = extract_requirements(jd)
        self.assertEqual(spec.status, "accepted")
        self.assertEqual(spec.languages, ("Python", "Rust"))
        self.assertIn("static analysis", spec.domains)
        self.assertIn("formal verification", spec.domains)
        self.assertIn("testing", spec.domains)

    def test_fairness_and_permutation_invariance(self):
        jd = "Backend Systems Engineer: Python, static analysis, caching, and testing."
        spec = extract_requirements(jd)

        cand_a = {
            "candidate_id": "gh:org/alpha-verifier",
            "repo_url": "repo://org/alpha-verifier",
            "language": "Python",
            "description": "Zero-execution static analysis and caching library with testing.",
            "topics": ["static analysis", "caching", "testing"],
            "has_license": True,
            "has_tests_hint": True,
            "name": "Alice Smith",
            "location": "San Francisco",
            "university": "MIT",
            "followers": 99999,
        }
        cand_b = {
            "candidate_id": "gh:org/beta-cache",
            "repo_url": "repo://org/beta-cache",
            "language": "Python",
            "description": "Simple caching helper.",
            "topics": ["caching"],
            "has_license": True,
            "has_tests_hint": False,
            "name": "Bob Jones",
            "location": "Unknown",
            "followers": 1,
        }

        res1 = evaluate_candidates(spec, [cand_a, cand_b])
        self.assertEqual(res1["status"], "ok")
        self.assertEqual([r["candidate_id"] for r in res1["ranking"]], ["gh:org/alpha-verifier", "gh:org/beta-cache"])
        self.assertIn("name", res1["fairness_audit"]["identity_fields_redacted"])
        self.assertIn("university", res1["fairness_audit"]["identity_fields_redacted"])
        self.assertFalse(res1["fairness_audit"]["outreach_performed"])
        self.assertFalse(res1["fairness_audit"]["private_data_accessed"])

        # Flip personal identity fields & reverse input order -> identical scores and ranking
        cand_a_mut = dict(cand_a, name="Zed", location="Mars", university="None", followers=0, email="z@example.com")
        cand_b_mut = dict(cand_b, name="Famous Dev", location="NYC", university="Stanford", followers=500000)
        res2 = evaluate_candidates(spec, [cand_b_mut, cand_a_mut])
        self.assertEqual(res1["ranking"], res2["ranking"])

    def test_cli_offline_fixture_end_to_end(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            fixture = root / "candidates.json"
            out_path = root / "shortlist.json"
            fixture.write_text(json.dumps([
                {
                    "candidate_id": "gh:demo/repo1",
                    "repo_url": "repo://demo/repo1",
                    "language": "Go",
                    "description": "Distributed systems rate limiter with concurrency controls",
                    "topics": ["distributed systems", "concurrency"],
                    "has_license": True,
                    "has_tests_hint": True,
                }
            ]), encoding="utf-8")
            proc = subprocess.run(
                [
                    sys.executable, "-m", "bonus_sourcing.sourcing",
                    "--jd", "Need a Go engineer for distributed systems and concurrency.",
                    "--inline-jd",
                    "--fixture", str(fixture),
                    "--out", str(out_path),
                ],
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(proc.returncode, 0, proc.stderr)
            payload = json.loads(out_path.read_text(encoding="utf-8"))
            self.assertEqual(payload["status"], "ok")
            self.assertEqual(payload["source_mode"], "offline_fixture")
            self.assertEqual(payload["ranking"][0]["evidence_score"], 100)


if __name__ == "__main__":
    unittest.main()

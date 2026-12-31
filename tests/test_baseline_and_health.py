"""Tests for Cycle 2 features: deterministic health scoring, baseline diffing, CI workflow, and dashboard diff UI."""

import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from forkpoint.audit import render_audit_html
from forkpoint.baseline import (
    compute_health_score,
    diff_audits,
    finding_fingerprints,
    generate_github_workflow,
    render_diff_markdown,
)
from forkpoint.present import render_pr_markdown, render_share_card_svg


def _make_report(
    revision: str = "aaa111111111",
    contracts: list | None = None,
    regressions: list | None = None,
    boundaries: list | None = None,
    idempotence: list | None = None,
    commutativity: list | None = None,
    reachability: list | None = None,
) -> dict:
    contracts = contracts or []
    regressions = regressions or []
    boundaries = boundaries or []
    idempotence = idempotence or []
    commutativity = commutativity or []
    reachability = reachability or []
    idem_cx = sum(1 for x in idempotence if x.get("status") == "counterexample")
    comm_cx = sum(1 for x in commutativity if x.get("status") == "counterexample")
    dead_st = sum(1 for x in reachability if x.get("status") == "dead_states_detected")
    return {
        "status": "audited",
        "repo": "demo-repo",
        "revision": revision,
        "languages": ["Python"],
        "files_indexed": 4,
        "audit_sha256": "deadbeef" * 8,
        "telemetry": {"elapsed_ms": 12.5, "analysis_cache": {"hit_rate": 0.5}},
        "summary": {
            "boundary_witnesses": len(boundaries),
            "stateful_witnesses": 0,
            "composed_witnesses": 0,
            "idempotence_counterexamples": idem_cx,
            "commutativity_counterexamples": comm_cx,
            "dead_state_functions": dead_st,
            "historical_regressions": len(regressions),
            "contract_violations": len(contracts),
            "exportable_test_files": 0,
        },
        "scorecard": {
            "total_witnesses": len(boundaries),
            "total_invariant_violations": idem_cx + comm_cx + dead_st,
            "languages_verified": ["Python"],
            "zero_execution_guarantee": True,
        },
        "boundary_witnesses": boundaries,
        "stateful_witnesses": [],
        "composed_witnesses": [],
        "idempotence_findings": idempotence,
        "commutativity_findings": commutativity,
        "reachability_findings": reachability,
        "historical_regressions": regressions,
        "contract_violations": contracts,
        "exported_tests": {},
    }


class TestBaselineAndHealth(unittest.TestCase):
    def test_health_score_grades_and_caps(self):
        self.assertEqual(compute_health_score(_make_report())["grade"], "A")
        self.assertEqual(compute_health_score(_make_report())["score"], 100)

        # 1 contract (-20) => 80 (B)
        r_b = _make_report(contracts=[{"rule_id": "R1", "path": "a.py", "function": "f", "kind": "invariant", "reason": "x"}])
        h_b = compute_health_score(r_b)
        self.assertEqual((h_b["score"], h_b["grade"]), (80, "B"))

        # 2 contracts (-40) => 60 (C)
        r_c = _make_report(contracts=[{"rule_id": f"R{i}"} for i in range(2)])
        self.assertEqual(compute_health_score(r_c)["grade"], "C")

        # 3 contracts (-60, capped) => 40 (D); 4 contracts still capped at -60 => 40 (D)
        r_d = _make_report(contracts=[{"rule_id": f"R{i}"} for i in range(4)])
        self.assertEqual(compute_health_score(r_d)["score"], 40)
        self.assertEqual(compute_health_score(r_d)["grade"], "D")

        # 3 contracts (-60) + 1 regression (-15) => 25 (F)
        r_f = _make_report(
            contracts=[{"rule_id": f"R{i}"} for i in range(3)],
            regressions=[{"path": "a.py", "function": "f", "events": ["e1"], "previous_revision": "1", "current_revision": "2", "initial": "s0", "previous_trace": ["s1"], "current_trace": ["s2"]}],
        )
        self.assertEqual((compute_health_score(r_f)["score"], compute_health_score(r_f)["grade"]), (25, "F"))

        # All categories maxed out still clamps at 0
        r_zero = _make_report(
            contracts=[{"rule_id": f"R{i}"} for i in range(5)],
            regressions=[{"path": "a.py", "function": f"f{i}"} for i in range(5)],
            reachability=[{"status": "dead_states_detected"} for _ in range(5)],
            commutativity=[{"status": "counterexample"} for _ in range(5)],
            idempotence=[{"status": "counterexample"} for _ in range(5)],
        )
        self.assertEqual(compute_health_score(r_zero)["score"], 0)
        self.assertEqual(compute_health_score(r_zero)["grade"], "F")

    def test_fingerprints_and_diff_audits(self):
        shared_bw = {"path": "m.py", "language": "Python", "line": 3, "function": "f", "parameter": "x", "comparison": ">", "argument": 10, "expected": True, "alternative": False}
        resolved_reg = {"path": "old.py", "function": "g", "events": ["ev1"], "previous_revision": "aaa", "current_revision": "bbb", "initial": "a", "previous_trace": ["b"], "current_trace": ["c"]}
        new_cv = {"rule_id": "NO_BYPASS", "path": "auth.py", "function": "check", "kind": "invariant", "reason": "bypass"}

        base = _make_report(revision="base11111111", boundaries=[shared_bw], regressions=[resolved_reg])
        curr = _make_report(revision="curr22222222", boundaries=[shared_bw], contracts=[new_cv])

        fps = finding_fingerprints(curr)
        self.assertEqual(len(fps), 2)
        self.assertEqual(sum(1 for x in fps.values() if x["blocking"]), 1)

        diff = diff_audits(base, curr)
        self.assertEqual(diff["summary"]["new_count"], 1)
        self.assertEqual(diff["summary"]["new_blocking_count"], 1)
        self.assertEqual(diff["summary"]["resolved_count"], 1)
        self.assertEqual(diff["summary"]["persistent_count"], 1)
        self.assertEqual(diff["health_delta"], -5)  # 85 -> 80

        md = render_diff_markdown(diff)
        self.assertIn("Forkpoint Baseline Diff", md)
        self.assertIn("New Findings (1)", md)
        self.assertIn("Resolved Findings (1)", md)
        self.assertIn("NO_BYPASS", md)

    def test_github_workflow_and_cli_exit_codes(self):
        wf = generate_github_workflow("forkpoint")
        self.assertIn("github/codeql-action/upload-sarif@v3", wf)
        self.assertIn("forkpoint.audit", wf)
        self.assertIn("forkpoint-audit.html", wf)

        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            base_p = tmp / "base.json"
            curr_p = tmp / "curr.json"
            ci_p = tmp / "workflow.yml"
            base_p.write_text(json.dumps(_make_report(revision="base111")), encoding="utf-8")
            curr_p.write_text(
                json.dumps(_make_report(revision="curr222", contracts=[{"rule_id": "C1", "path": "a.py", "function": "f", "kind": "invariant", "reason": "bad"}])),
                encoding="utf-8",
            )
            proc = subprocess.run(
                [sys.executable, "-m", "forkpoint.baseline", "diff", str(base_p), str(curr_p), "--format", "markdown", "--fail-on-new"],
                capture_output=True, text=True, check=False,
            )
            self.assertEqual(proc.returncode, 2)
            self.assertIn("New Findings (1)", proc.stdout)

            proc_ok = subprocess.run(
                [sys.executable, "-m", "forkpoint.baseline", "diff", str(base_p), str(base_p), "--fail-on-new"],
                capture_output=True, text=True, check=False,
            )
            self.assertEqual(proc_ok.returncode, 0)

            proc_ci = subprocess.run(
                [sys.executable, "-m", "forkpoint.baseline", "init-ci", "--repo-name", "demo", "--out", str(ci_p)],
                capture_output=True, text=True, check=False,
            )
            self.assertEqual(proc_ci.returncode, 0)
            self.assertIn("demo", ci_p.read_text(encoding="utf-8"))

    def test_presenters_and_dashboard_cycle2_ui(self):
        rep = _make_report(
            contracts=[{"rule_id": "C1", "path": "auth.py", "function": "verify", "kind": "invariant", "reason": "missing check"}],
            boundaries=[{"path": "m.py", "language": "Python", "line": 2, "function": "f", "parameter": "x", "comparison": ">=", "argument": 5, "expected": True, "alternative": False}],
        )
        md = render_pr_markdown(rep)
        self.assertIn("Health:", md)
        self.assertIn("80/100 (B)", md)

        svg = render_share_card_svg(rep)
        self.assertIn("HEALTH 80/100 (B)", svg)

        html_doc = render_audit_html(rep)
        for token in (
            'id="verified-health"',
            "Health: 80/100 (B)",
            'id="live-readiness"',
            'id="diff-modal"',
            'data-score-cat="contract"',
            "handleBaselineFile",
            "Compare Baseline",
        ):
            self.assertIn(token, html_doc)


if __name__ == "__main__":
    unittest.main()

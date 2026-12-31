"""Tests for F1-F9 visual presenters, CI exports, and upgraded interactive dashboard."""

import csv
import io
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest
import xml.etree.ElementTree as ET

from forkpoint.audit import render_audit_html
from forkpoint.demo import run_polyglot_demo
from forkpoint.present import (
    render_findings_csv,
    render_mermaid_diagrams,
    render_pr_markdown,
    render_share_card_svg,
    render_status_badge_svg,
)


def _sample_report(*, with_issues: bool = True) -> dict:
    return {
        "status": "audited",
        "repo": "demo-repo",
        "revision": "abcdef1234567890abcdef1234567890abcdef12",
        "audit_sha256": "0123456789abcdef0123456789abcdef0123456789abcdef0123456789abcdef",
        "languages": ["Python", "TypeScript", "Go", "Rust"],
        "files_indexed": 6,
        "telemetry": {"elapsed_ms": 12.4, "analysis_cache": {"hit_rate": 0.75}},
        "summary": {
            "boundary_witnesses": 2,
            "stateful_witnesses": 1,
            "composed_witnesses": 1,
            "idempotence_counterexamples": 1 if with_issues else 0,
            "idempotence_clean": 0,
            "commutativity_counterexamples": 0,
            "dead_state_functions": 0,
            "historical_regressions": 1 if with_issues else 0,
            "contract_violations": 1 if with_issues else 0,
            "exportable_test_files": 1,
        },
        "scorecard": {
            "total_witnesses": 4,
            "total_invariant_violations": 1 if with_issues else 0,
            "languages_verified": ["Go", "Python", "Rust", "TypeScript"],
            "zero_execution_guarantee": True,
        },
        "boundary_witnesses": [
            {
                "path": "src/limits.go",
                "language": "Go",
                "function": "Allow",
                "parameter": "count",
                "line": 4,
                "comparison": "<=",
                "argument": 25,
                "expected": True,
                "alternative": False,
            },
            {
                "path": "src/tier.rs",
                "language": "Rust",
                "function": "tier",
                "parameter": "score",
                "line": 3,
                "comparison": ">=",
                "argument": 90,
                "expected": 2,
                "alternative": 1,
            },
        ],
        "stateful_witnesses": [
            {
                "id": "sw-1",
                "path": "router.py",
                "function": "transition",
                "hypothesis": "missing_tick_branch",
                "initial": "open",
                "events": ["close", "tick"],
                "reference_trace": ["closed", "active"],
                "alternative_trace": ["closed", "closed"],
                "expected": "active",
                "alternative": "closed",
                "evidence": [{"start_line": 4, "end_line": 4, "path": "router.py"}],
            }
        ],
        "composed_witnesses": [
            {
                "path": "admit.py",
                "function": "admit",
                "parameter": "n",
                "argument": 4,
                "expected": "allow",
                "alternative": "deny",
                "changed_guard": {"path": "admit.py", "line": 2, "original": "<=", "replacement": "<"},
            }
        ],
        "idempotence_findings": (
            [{"path": "router.py", "function": "transition", "status": "counterexample",
              "events": ["tick", "tick"], "trace": ["active", "closed"], "checks": 2, "evidence": []}]
            if with_issues else []
        ),
        "commutativity_findings": [],
        "reachability_findings": [],
        "historical_regressions": (
            [{
                "path": "router.py",
                "function": "transition",
                "previous_revision": "111111111111",
                "current_revision": "222222222222",
                "initial": "open",
                "events": ["close", "tick"],
                "previous_trace": ["closed", "processing"],
                "current_trace": ["closed", "active"],
            }]
            if with_issues else []
        ),
        "contract_violations": (
            [{"path": "router.py", "function": "transition", "rule_id": "no_skip",
              "kind": "invariant", "status": "violated", "reason": "Skipped state | check order"}]
            if with_issues else []
        ),
        "exported_tests": {"router.py": "def test_transition():\n    assert True\n"},
    }


class PresentAndDashboardTests(unittest.TestCase):
    def test_pr_markdown_review_and_pass_states(self):
        md_review = render_pr_markdown(_sample_report(with_issues=True))
        self.assertIn("REVIEW (3 finding(s) flagged)", md_review)
        self.assertIn("<details open><summary><strong>Contract Violations (1)</strong></summary>", md_review)
        self.assertIn("Skipped state \\| check order", md_review)
        self.assertIn("zero candidate code execution", md_review)

        md_pass = render_pr_markdown(_sample_report(with_issues=False))
        self.assertIn("PASS (0 blocking findings)", md_pass)

    def test_mermaid_state_diagram_export(self):
        mmd = render_mermaid_diagrams(_sample_report(with_issues=True))
        self.assertIn("```mermaid", mmd)
        self.assertIn("stateDiagram-v2", mmd)
        self.assertIn("Rival: closed", mmd)
        self.assertIn("Prev: processing", mmd)

        empty_mmd = render_mermaid_diagrams({"stateful_witnesses": [], "historical_regressions": []})
        self.assertTrue(empty_mmd.startswith("%% No stateful witnesses"))

    def test_findings_csv_valid_rfc4180(self):
        raw = render_findings_csv(_sample_report(with_issues=True))
        rows = list(csv.reader(io.StringIO(raw)))
        self.assertEqual(rows[0][0], "category")
        categories = {r[0] for r in rows[1:]}
        self.assertEqual(categories, {"boundary", "stateful", "composed", "regression", "contract", "idempotence"})

    def test_badge_and_share_card_are_valid_svg(self):
        badge_ok = render_status_badge_svg(_sample_report(with_issues=False))
        root_ok = ET.fromstring(badge_ok)
        self.assertTrue(root_ok.tag.endswith("svg"))
        self.assertIn("verified", badge_ok)

        badge_warn = render_status_badge_svg(_sample_report(with_issues=True))
        ET.fromstring(badge_warn)
        self.assertIn("3 issues", badge_warn)

        card = render_share_card_svg(_sample_report(with_issues=True))
        root_card = ET.fromstring(card)
        self.assertEqual(root_card.attrib.get("width"), "1200")
        self.assertEqual(root_card.attrib.get("height"), "630")
        self.assertIn("demo-repo", card)

    def test_dashboard_html_contains_f4_through_f9_features(self):
        page = render_audit_html(_sample_report(with_issues=True))
        for token in (
            "default-src 'none'; style-src 'unsafe-inline'; script-src 'unsafe-inline'; base-uri 'none'",
            'id="file-tree"',
            'data-path="src/limits.go"',
            'id="dist-chart"',
            'id="cmdk"',
            'data-theme',
            'prefers-reduced-motion: reduce',
            'class="triage-select"',
            'data-triage-btn="reviewed"',
            'focusTraceNode(this)',
            'id="audit-markdown"',
            'id="audit-mermaid"',
            'id="audit-csv"',
            "Contract Violation",
        ):
            self.assertIn(token, page)

    def test_present_cli_and_polyglot_demo_outputs(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            report_path = root / "report.json"
            report_path.write_text(json.dumps(_sample_report()), encoding="utf-8")
            for fmt, ext in (("markdown", "md"), ("mermaid", "mmd"), ("badge", "svg"), ("card", "svg"), ("csv", "csv")):
                out = root / f"out-{fmt}.{ext}"
                proc = subprocess.run(
                    [sys.executable, "-m", "forkpoint.present", str(report_path), "--format", fmt, "--out", str(out)],
                    capture_output=True, text=True, check=True,
                )
                self.assertEqual(json.loads(proc.stdout)["status"], "ok")
                self.assertTrue(out.exists() and out.stat().st_size > 0)

            demo_html = root / "showcase.html"
            res = run_polyglot_demo(
                demo_html,
                out_markdown=root / "pr.md",
                out_mermaid=root / "states.mmd",
                out_badge=root / "badge.svg",
                out_card=root / "card.svg",
                out_csv=root / "findings.csv",
            )
            self.assertTrue(res["integrity_valid"])
            self.assertEqual(len(res["outputs"]), 5)
            self.assertTrue(demo_html.exists())


if __name__ == "__main__":
    unittest.main()

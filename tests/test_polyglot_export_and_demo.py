"""Tests for 7-language regression test export and the one-command polyglot demo showcase."""

import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest

from forkpoint.demo import run_polyglot_demo
from forkpoint.export import export_regression_tests
from forkpoint.repository import Source


class PolyglotExportAndDemoTests(unittest.TestCase):
    def test_polyglot_regression_test_generation_across_six_non_python_languages(self):
        rev = "a" * 40
        go_test = export_regression_tests(
            Source("svc", "limits.go", "package limits\nfunc Allow(count int) bool { return count <= 25 }\n"), rev,
        )
        self.assertIn("func TestForkpointBoundary1_Allow(t *testing.T)", go_test)
        self.assertIn("true", go_test)

        rs_test = export_regression_tests(
            Source("svc", "tier.rs", "pub fn tier(score: i32) -> i32 { if score >= 90 { 2 } else { 1 } }\n"), rev,
        )
        self.assertIn("#[cfg(test)]", rs_test)
        self.assertIn("fn test_boundary_1_tier()", rs_test)

        ts_test = export_regression_tests(
            Source("svc", "quota.ts", "export function checkQuota(count: number): boolean { return count <= 10; }\n"), rev,
        )
        self.assertIn("node:test", ts_test)
        self.assertIn("checkQuota(10)", ts_test)

        java_test = export_regression_tests(
            Source("svc", "Quota.java", "class Quota { boolean ok(int n) { return n >= 5; } }\n"), rev,
        )
        self.assertIn("@Test", java_test)
        self.assertIn("testBoundary1_ok", java_test)

        c_test = export_regression_tests(
            Source("svc", "clamp.c", "int is_valid(int n) { return n >= 0; }\n"), rev,
        )
        self.assertIn("#include <assert.h>", c_test)
        self.assertIn("is_valid(0)", c_test)

    def test_polyglot_demo_showcase_end_to_end(self):
        with TemporaryDirectory() as directory:
            root = Path(directory)
            html_out = root / "showcase.html"
            sarif_out = root / "showcase.sarif"
            intoto_out = root / "showcase.intoto.json"
            result = run_polyglot_demo(html_out, out_sarif=sarif_out, out_intoto=intoto_out)
            self.assertTrue(result["integrity_valid"])
            self.assertGreaterEqual(result["summary"]["boundary_witnesses"], 4)
            self.assertGreaterEqual(result["summary"]["stateful_witnesses"], 1)
            self.assertGreaterEqual(result["summary"]["composed_witnesses"], 1)
            self.assertEqual(result["summary"]["historical_regressions"], 1)
            self.assertEqual(result["scorecard"]["total_invariant_violations"], 3)
            self.assertGreaterEqual(result["summary"]["exportable_test_files"], 5)
            html_text = html_out.read_text(encoding="utf-8")
            self.assertIn("Invariants (3)", html_text)
            self.assertIn("Copy Test", html_text)
            self.assertTrue(json.loads(sarif_out.read_text(encoding="utf-8"))["version"] == "2.1.0")
            self.assertIn("in-toto.io/Statement/v1", intoto_out.read_text(encoding="utf-8"))

            cli_out = subprocess.check_output([
                sys.executable, "-m", "forkpoint.demo", "--out", str(root / "cli.html"),
            ], text=True)
            self.assertEqual(json.loads(cli_out)["status"], "ok")

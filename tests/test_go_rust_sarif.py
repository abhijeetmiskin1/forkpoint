"""Tests for Go/Rust static boundary witnesses and SARIF 2.1.0 CI/CD export."""

import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest

from forkpoint.audit import audit_repository, render_audit_sarif
from forkpoint.language_semantics import language_witnesses
from forkpoint.repository import Source


GO_CODE = """\
package limits

func Allow(count int) bool {
    return count <= 25
}

func Tier(score int32) int32 {
    if score >= 90 {
        return 1
    }
    return 0
}
"""

RUST_CODE = """\
pub fn allow(count: i32) -> bool {
    count < 10
}

fn tier(score: i32) -> i32 {
    if score >= 50 {
        return 2;
    }
    return 1;
}
"""


class GoRustAndSarifTests(unittest.TestCase):
    def test_go_and_rust_boundary_witnesses_and_unsafe_abstention(self):
        go_witnesses = language_witnesses(Source("svc", "limits.go", GO_CODE))
        self.assertEqual(len(go_witnesses), 2)
        self.assertEqual((go_witnesses[0].function, go_witnesses[0].argument, go_witnesses[0].expected),
                         ("Allow", 25, True))
        self.assertEqual((go_witnesses[1].function, go_witnesses[1].argument, go_witnesses[1].expected, go_witnesses[1].alternative),
                         ("Tier", 90, 1, 0))

        rs_witnesses = language_witnesses(Source("svc", "limits.rs", RUST_CODE))
        self.assertEqual(len(rs_witnesses), 2)
        self.assertEqual((rs_witnesses[0].function, rs_witnesses[0].argument, rs_witnesses[0].expected),
                         ("allow", 10, False))
        self.assertEqual((rs_witnesses[1].function, rs_witnesses[1].argument, rs_witnesses[1].expected, rs_witnesses[1].alternative),
                         ("tier", 50, 2, 1))

        rs_expr = "// Quota check!\npub fn expr_tier(score: i32) -> i32 { if score >= 50 { 2 } else { 1 } }\n"
        expr_w = language_witnesses(Source("svc", "expr.rs", rs_expr))
        self.assertEqual(len(expr_w), 1)
        self.assertEqual((expr_w[0].function, expr_w[0].argument, expr_w[0].expected, expr_w[0].alternative),
                         ("expr_tier", 50, 2, 1))

        # Token-lexed multi-parameter, block-commented, and reversed-comparison Go & Rust functions
        go_multi = (
            "package limits\n"
            "func Check(tag string, a, count int) bool {\n"
            "    /* reversed comparison */\n"
            "    return 25 >= count\n"
            "}\n"
        )
        gm = language_witnesses(Source("svc", "multi.go", go_multi))
        self.assertEqual(len(gm), 1)
        self.assertEqual((gm[0].function, gm[0].parameter, gm[0].comparison, gm[0].argument, gm[0].expected),
                         ("Check", "count", "<=", 25, True))

        rs_multi = (
            "pub fn gate(\n"
            "    flag: bool,\n"
            "    score: i32,\n"
            ") -> i32 {\n"
            "    /* reversed inclusive guard */\n"
            "    if 50 <= score { 2 } else { 1 }\n"
            "}\n"
        )
        rm = language_witnesses(Source("svc", "multi.rs", rs_multi))
        self.assertEqual(len(rm), 1)
        self.assertEqual((rm[0].function, rm[0].parameter, rm[0].comparison, rm[0].argument, rm[0].expected, rm[0].alternative),
                         ("gate", "score", ">=", 50, 2, 1))

        # Unsafe blocks and macros must abstain.
        self.assertEqual(language_witnesses(Source("svc", "u.rs", "unsafe fn f(x: i32) -> bool { x < 5 }")), [])
        self.assertEqual(language_witnesses(Source("svc", "m.rs", "fn f(x: i32) -> bool { panic!(); x < 5 }")), [])
        self.assertEqual(language_witnesses(Source("svc", "u.go", "import \"unsafe\"\nfunc f(x int) bool { return x < 5 }")), [])

    def test_sarif_2_1_0_output_and_cli(self):
        with TemporaryDirectory() as directory:
            root = Path(directory)
            repo = root / "polyglot"
            repo.mkdir()
            for cmd in (
                ["git", "-C", str(repo), "init", "-q", "-b", "main"],
                ["git", "-C", str(repo), "config", "user.name", "Test"],
                ["git", "-C", str(repo), "config", "user.email", "test@example.invalid"],
            ):
                subprocess.run(cmd, check=True)
            (repo / "limits.go").write_text(GO_CODE, encoding="utf-8")
            (repo / "limits.rs").write_text(RUST_CODE, encoding="utf-8")
            subprocess.run(["git", "-C", str(repo), "add", "."], check=True)
            subprocess.run(["git", "-C", str(repo), "commit", "-qm", "init"], check=True)

            report = audit_repository(repo, authorized_root=root)
            self.assertEqual(report["summary"]["boundary_witnesses"], 4)
            sarif = render_audit_sarif(report)
            self.assertEqual(sarif["version"], "2.1.0")
            self.assertEqual(sarif["$schema"], "https://json.schemastore.org/sarif-2.1.0.json")
            run = sarif["runs"][0]
            self.assertEqual(run["tool"]["driver"]["name"], "Forkpoint")
            self.assertEqual(len(run["results"]), 4)
            for item in run["results"]:
                self.assertIn("primaryLocationLineHash", item["partialFingerprints"])
                self.assertGreaterEqual(item["locations"][0]["physicalLocation"]["region"]["startLine"], 1)

            cli_out = subprocess.check_output([
                sys.executable, "-m", "forkpoint.audit", str(repo),
                "--authorized-root", str(root), "--format", "sarif",
            ], text=True)
            parsed = json.loads(cli_out)
            self.assertEqual(parsed["version"], "2.1.0")
            self.assertEqual(len(parsed["runs"][0]["results"]), 4)

    def test_polyglot_agent_claim_verification_for_go_and_rust(self):
        from forkpoint.export import verify_agent_claim

        go_ok = verify_agent_claim(
            Source("svc", "limits.go", GO_CODE), "a" * 40,
            function="Allow", claim_kind="boundary_return", argument=25, claimed_output=True,
        )
        self.assertEqual(go_ok.status, "verified")
        rs_bad = verify_agent_claim(
            Source("svc", "limits.rs", RUST_CODE), "a" * 40,
            function="allow", claim_kind="boundary_return", argument=10, claimed_output=True,
        )
        self.assertEqual(rs_bad.status, "refuted")
        self.assertEqual(rs_bad.expected, False)
        self.assertEqual(rs_bad.counterexample, (10,))

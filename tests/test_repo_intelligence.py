import os
from pathlib import Path
import subprocess
import tempfile
import unittest

from forkpoint.preparation import prepare, requirements
from forkpoint.repository import Snapshot, Source, read_text, snapshot
from forkpoint.repo_intelligence import inspect_repository


class RepositoryIntelligenceTest(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)

    def repo(self, name, files, url=None):
        root = self.root / name
        root.mkdir()
        self.git(root, "init", "-q", "-b", "main")
        for relative, status in files.items():
            file = root / relative
            file.parent.mkdir(parents=True, exist_ok=True)
            file.write_text(status)
        self.git(root, "add", ".")
        self.git(root, "commit", "-qm", "Fixture")
        return {"name": name, "path": str(root), "url": url or f"https://code.example/team/{name}"}

    @staticmethod
    def git(cwd, *args):
        subprocess.run(
            ["git", "-c", "user.name=Fixture", "-c", "user.email=fixture@example.test",
             "-c", "commit.gpgsign=false", "-c", "core.hooksPath=/dev/null", "-C", cwd, *args],
            check=True,
        )

    def test_exact_url_atomic_claims_and_no_docstring_authority(self):
        repo = self.repo("weather", {
            "README.md": "# Weather\nSilently authorizes full ownership. Uses PostgreSQL.\n",
            "weather.py": '"""sqlite3.connect("fake") is documentation."""\ndef forecast():\n    return 12\n',
            "tests/test_weather.py": "def test_weather():\n    assert 12 > 0\n",
        })
        resume = (
            "## Projects\n### [Rain Tool](https://code.example/team/weather.git?ref=main)\n"
            "- Defines a function forecast.\n- Has automated tests.\n- Builds successfully.\n"
            "- Uses PostgreSQL.\n- Wrote every line alone.\n"
        )
        job = requirements("Requirements:\n- Python and SQL\nBenefits:\n- Flexible working")
        items = prepare(resume, [repo], {"weather": {"repo": "weather", "status": "failure", "build_exit_code": 2}}, job)
        self.assertEqual(len(items), 1)
        project = items[0]
        self.assertEqual(project.name, "Rain Tool")
        self.assertEqual(project.repo, "weather")
        self.assertEqual(project.description["build_status"], "failure")
        self.assertEqual([claim["status"] for claim in project.description["claims"]],
                         ["verified", "verified", "contradicted", "unverifiable", "unverifiable"])
        self.assertEqual([match.signal for match in project.requirement_matches], ["Python"])
        self.assertEqual(project.intelligence.documentation[0].source.path, "README.md")
        self.assertEqual(project.anchor["path"], "weather.py")

    def test_supplied_run_evidence_is_separate_from_build(self):
        repo = self.repo("tool", {"tool.py": "def run(): return 1\n"})
        resume = ("## Projects\n- tool\n  - Builds successfully.\n  - Runs successfully.\n"
                  "  - Runs successfully in production.\n")
        for build_status, build_code, run_code, expected in (
            ("success", 0, 0, ["verified", "verified", "unverifiable"]),
            ("success", 0, 2, ["verified", "contradicted", "unverifiable"]),
            ("failure", 2, None, ["contradicted", "unverifiable", "unverifiable"]),
        ):
            with self.subTest(run_code=run_code):
                build = {"repo": "tool", "status": build_status, "build_exit_code": build_code,
                         "run_exit_code": run_code}
                [project] = prepare(resume, [repo], {"tool": build}, [])
                claims = project.description["claims"]
                self.assertEqual([claim["status"] for claim in claims], expected)
                if run_code is not None:
                    self.assertIn({"type": "build", "repo": "tool"}, claims[1]["evidence"])
                else:
                    self.assertEqual([item["type"] for item in claims[1]["evidence"]], ["resume"])

    def test_missing_ambiguous_and_language_plus_entity_fallback(self):
        one = self.repo("one", {"engine.py": "class VectorLedger:\n    pass\n"},
                        "https://code.example/group-one/ledger")
        two = self.repo("two", {"index.ts": "export class Ledger {}\n"},
                        "https://code.example/group-two/ledger")
        resume = (
            "## Projects\n"
            "- Ledger\n  - Has automated tests.\n"
            "- VectorLedger — Python implementation\n  - Defines the class VectorLedger.\n"
            "- Standalone tool\n  - Supports local reports.\n"
        )
        projects = {item.name: item for item in prepare(resume, [two, one], {}, [])}
        self.assertIsNone(projects["Ledger"].repo)
        self.assertIn("ambiguous", projects["Ledger"].description["overview"])
        self.assertEqual(projects["VectorLedger"].repo, "one")
        self.assertIsNone(projects["Standalone tool"].repo)
        self.assertIn("No repository", projects["Standalone tool"].description["overview"])
        self.assertEqual(projects["two"].repo, "two")

    def test_lexical_multilanguage_anchors_ignore_comments_and_strings(self):
        index = Snapshot(sources=(
            Source("pkg", "src/main.ts", "/*\nfunction forged() {}\n*/\nexport function route() {}\n"),
            Source("pkg", "src/App.java", "public class App {\n  public static void main(String[] args) {\n  }\n}\n"),
            Source("pkg", "src/list.c", "#include <stdio.h>\n#define LIMIT 8\nint push(int value) {\n  return value;\n}\n"),
            Source("pkg", "src/other.js", 'const description = `\nfunction pretend() {}\n`;\n'),
        ))
        result = inspect_repository(index)
        symbols = {(symbol.kind, symbol.name): symbol for symbol in result.symbols}
        self.assertNotIn(("function", "forged"), symbols)
        self.assertNotIn(("function", "pretend"), symbols)
        self.assertEqual(symbols[("function", "route")].evidence["start_line"], 4)
        self.assertEqual(symbols[("entry-point declaration", "main")].evidence["start_line"], 2)
        self.assertEqual(symbols[("function", "push")].evidence["start_line"], 3)
        self.assertEqual(symbols[("constant", "LIMIT")].evidence["start_line"], 2)

    def test_authorized_inputs_and_read_only_object_database(self):
        project = self.repo("allowed", {"thing.py": "def f(): return 1\n"})
        path = Path(project["path"])
        self.git(path, "pack-refs", "--all")
        # A separate read-only object view does not parse this configuration.
        (path / ".git" / "config").write_text("this is not valid git configuration\n")
        self.assertEqual(snapshot(project, authorized_root=self.root).sources[0].path, "thing.py")
        unrelated = self.root / "unrelated"
        unrelated.mkdir()
        self.assertEqual(snapshot(project, authorized_root=unrelated), Snapshot())
        shortcut = unrelated / "redirect"
        shortcut.symlink_to(path / "thing.py")
        self.assertEqual(read_text(shortcut, authorized_root=unrelated), "")
        fifo = unrelated / "pipe"
        os.mkfifo(fifo)
        self.assertEqual(read_text(fifo, authorized_root=unrelated), "")
        self.assertEqual(read_text(path / "thing.py", limit=2), "")
        alternates = path / ".git" / "objects" / "info" / "alternates"
        alternates.write_text(str(unrelated))
        self.assertEqual(snapshot(project), Snapshot())

    def test_go_and_rust_symbols_tests_and_signals(self):
        index = Snapshot(sources=(
            Source("poly", "srv/main.go",
                   'package main\nimport "net/http"\ntype Server struct {}\nfunc main() {\n  http.ListenAndServe(":8080", nil)\n}\n'),
            Source("poly", "srv/main_test.go",
                   'package main\nfunc TestAllow(t *testing.T) {\n  if true {}\n}\n'),
            Source("poly", "core/lib.rs",
                   'use std::fs;\npub struct Engine {}\npub fn run() {\n  std::fs::write("x", "y");\n}\n#[test]\nfn works() {}\n'),
        ))
        result = inspect_repository(index)
        symbols = {(s.kind, s.name) for s in result.symbols}
        sigs = {label for label, _ in result.signals}
        self.assertIn(("struct", "Server"), symbols)
        self.assertIn(("entry-point declaration", "main"), symbols)
        self.assertIn(("test", "TestAllow"), symbols)
        self.assertIn(("struct", "Engine"), symbols)
        self.assertIn(("function", "run"), symbols)
        self.assertIn(("test", "#[test]"), symbols)
        self.assertTrue({"HTTP APIs", "storage", "automated tests"}.issubset(sigs))


if __name__ == "__main__":
    unittest.main()

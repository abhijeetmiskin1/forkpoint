import unittest

from forkpoint.language_semantics import language_witnesses
from forkpoint.repository import Source
from forkpoint.witness import witnesses


def source(path, body):
    return Source("language_fixture", path, body)


class CrossLanguageTests(unittest.TestCase):
    def test_named_synchronous_arrow_boundaries(self):
        examples = {
            "limit.js": ("export const limit = (count) => { return count < 5; };", False),
            "limit.ts": ("export const limit = (count: number): number => "
                         "{ if (count <= 5) return 202; return 429; };", 202),
        }
        for path, (body, expected) in examples.items():
            with self.subTest(path=path):
                witness, = language_witnesses(source(path, body))
                self.assertEqual((witness.function, witness.argument), ("limit", 5))
                self.assertIs(type(witness.expected), type(expected))
                self.assertEqual(witness.expected, expected)
        for unsupported in (
            "const limit = async (count) => { return count < 5; };",
            "const limit = (count) => { return\ncount < 5; };",
            "function limit(count) { return\ncount < 5; }",
        ):
            self.assertEqual(language_witnesses(source("limit.js", unsupported)), [])

    def test_shared_guard_across_typed_domains(self):
        fixtures = {
            "guard.py": "def check(amount):\n    if amount <= -3:\n        return True\n    return False\n",
            "guard.js": "function check(amount) {\n if (amount <= -3) { return true; }\n return false;\n}",
            "guard.ts": "function check(amount: number): boolean {\n if (-3 >= amount) { return true; }\n return false;\n}",
            "guard.java": "class A { boolean check(int amount) {\n if (amount <= -3) { return true; }\n return false;\n}}",
            "guard.c": "int check(signed int amount) {\n if (amount <= -3) { return 1; }\n return 0;\n}",
        }
        for path, body in fixtures.items():
            with self.subTest(path=path):
                entry = source(path, body)
                match, = witnesses(entry) if path.endswith(".py") else language_witnesses(entry)
                expected, alternative = (1, 0) if path.endswith(".c") else (True, False)
                self.assertEqual((match.expected, match.alternative), (expected, alternative))
                self.assertEqual((match.parameter, match.comparison, match.argument), ("amount", "<=", -3))
                self.assertEqual(match.evidence["start_line"], 2)
                self.assertIs(match.check_guard("-3 >= amount"), True)
                self.assertIs(match.check_guard("amount < -3"), False)
                if not path.endswith(".py"):
                    self.assertIn(match.domain, match.question("fixture"))

    def test_c_comparison_return_has_integer_observables(self):
        cases = {
            "guard.js": ("function gate(k) { return k < 7; }", False, True),
            "guard.ts": ("function gate(k: number): boolean { return 7 > k; }", False, True),
            "guard.java": ("class A { boolean gate(int k) { return k < 7; } }", False, True),
            "guard.c": ("int gate(int k) { return k < 7; }", 0, 1),
        }
        for path, (body, expected, alternative) in cases.items():
            with self.subTest(path=path):
                match, = language_witnesses(source(path, body))
                self.assertFalse(match.branch_only)
                self.assertIs(type(match.expected), type(expected))
                self.assertIs(type(match.alternative), type(alternative))
                self.assertEqual((match.expected, match.alternative), (expected, alternative))
                self.assertEqual(match.function, "gate")

    def test_exact_return_for_single_guard_and_literal_fallback(self):
        cases = {
            "gate.js": "function gate(k) { if (k < 7) return 202; return 429; }",
            "gate.ts": "function gate(k: number): number { if (k < 7) { return 202; } return 429; }",
            "gate.java": "class A { int gate(int k) { if (k < 7) return 202; return 429; } }",
            "gate.c": "int gate(int k) { if (k < 7) { return 202; } return 429; }",
        }
        for path, body in cases.items():
            with self.subTest(path=path):
                match, = language_witnesses(source(path, body))
                self.assertFalse(match.branch_only)
                self.assertEqual((match.expected, match.alternative), (429, 202))
        self.assertEqual(language_witnesses(
            source("gate.js", "function gate(k) { if (k < 7) return\n202; return 429; }")
        ), [])

    def test_guard_for_stable_safe_integer_object_member(self):
        condition = "!Number.isSafeInteger(entry.cents) || entry.cents <= 0"
        template = "export async function check(entry: unknown) {\n if (%s) { return 422; }\n}"
        match, = language_witnesses(source("gateway.ts", template % condition))
        self.assertIs(match.expected, True)
        self.assertIs(match.alternative, False)
        self.assertIn("both reads", match.question("gateway"))
        self.assertIn("standard builtin", match.question("gateway"))
        self.assertIs(match.check_guard(condition), True)
        self.assertIs(match.check_guard(condition.replace(" <= ", " < ")), False)
        self.assertIsNone(match.check_guard("entry.cents <= 0"))
        for shadow in (
            "const Number = {isSafeInteger: () => false};",
            "Number.isSafeInteger = () => false;",
            "globalThis.Number.isSafeInteger = () => false;",
        ):
            with self.subTest(shadow=shadow):
                body = shadow + "\n" + template % condition
                self.assertEqual(language_witnesses(source("gateway.ts", body)), [])
        for changed in (
            condition.replace("||", "&&"),
            condition.replace("||", "| |"),
            condition.replace("|| entry.", "|| other."),
            condition.replace("0", "9007199254740992"),
        ):
            with self.subTest(changed=changed):
                self.assertEqual(language_witnesses(source("gateway.ts", template % changed)), [])

    def test_nonprimitive_or_lexically_ambiguous_fragments_abstain(self):
        cases = (
            ("guard.js", "function check(a) { const s = 'if (a < 2) { return 1; }'; }"),
            ("guard.js", "function check(a) { /* if (a < 2) { return 1; } */ }"),
            ("guard.js", "function check(a) { const r = /if (a < 2) {}/; }"),
            ("guard.js", "function check(a) { const s = `${a}`; if (a < 2) { return 1; } }"),
            ("guard.js", "function check(a) {\n<!-- if (a < 2) { return 1; }\n}"),
            ("guard.js", "function check(a) { if (a <= 9007199254740992) { return 1; } }"),
            ("guard.js", "function check(a) { if (a <= 4n) { return 1; } }"),
            ("guard.js", "function check(a) { if (a <= '4') { return 1; } }"),
            ("guard.js", "async function check(a) { return a <= 4; }"),
            ("guard.js", "function check(a) { if (a <= 4) { return 1; } if (a < 4) { return 2; } }"),
            ("guard.ts", "function check(a: any) { if (a <= 4) { return 1; } }"),
            ("guard.c", "int check(unsigned int a) { if (a < -1) { return 1; } }"),
            ("guard.c", "#define N x\nint check(int N) { if (N < 4) { return 1; } }"),
            ("guard.c", "int check(int a) { <% unsigned int a; if (a < -1) { return 1; } %> }"),
            ("guard.c", "int check(int a) { if (a <= -2147483648) { return 1; } }"),
            ("guard.java", r"class A { boolean check(int a) { // \u000a if (a < 3) { return true; } } }"),
            ("guard.java", "class A { int check(long a) { if (a < -1) { return 1; } } }"),
            ("guard.java", "class A { int check(int a) { if (a < 2147483648L) { return 1; } } }"),
            ("guard.java", "class A { boolean check(int x) { return x + 1 > x; } }"),
        )
        for path, body in cases:
            with self.subTest(path=path, body=body):
                self.assertEqual(language_witnesses(source(path, body)), [])


if __name__ == "__main__":
    unittest.main()

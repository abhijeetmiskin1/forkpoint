import unittest

from forkpoint.claims import composition_reason
from forkpoint.composition import composition_witnesses
from forkpoint.repository import Source


REVISION = "a" * 40


def source(path, body):
    return Source("queue", path, body)


class CompositionTest(unittest.TestCase):
    def test_unrelated_invalid_definition_prevents_module_evidence(self):
        otherwise_supported = "def rule(n): return n < 3\ndef query(n): return rule(n)\n"
        for invalid in ("def broken(x, x): return x\n", "def broken(x): break\n"):
            self.assertEqual(composition_witnesses((source("gate.py", invalid + otherwise_supported),),
                                                   REVISION), ())

    def test_only_a_distinguishing_intermediate_is_assessed(self):
        code = source("gateway.py", """\
def unused(n):
    return True
def rule(n):
    return n <= 3
def query(n):
    ignored = unused(n)
    return rule(n)
""")
        witness, = composition_witnesses((code,), REVISION)
        self.assertIsNone(composition_reason("unused returns True", "gate", witness))
        self.assertEqual(composition_reason("rule returns True", "gate", witness).interpretations, (True,))
        self.assertEqual(composition_reason("rule returns False", "gate", witness).interpretations, (False,))

    def test_observed_guard_difference_guides_shifted_boundary(self):
        code = source("backlog.py", """\
def estimate(size):
    return size < 41
def admits(size):
    return estimate(size * 2 - 101)
""")
        witness, = composition_witnesses((code,), REVISION)
        self.assertEqual((witness.argument, witness.expected, witness.alternative), (71, False, True))
        self.assertEqual(witness.reference_calls[0].arguments, (41,))

    def test_same_module_propagates_parameters_and_records_rival(self):
        code = source("queue.py", """\
def policy(count: int, reserve: int) -> bool:
    return count + reserve <= 5
def accept(count: int) -> str:
    if policy(count, 2):
        return "accept"
    return "reject"
""")
        witness, = composition_witnesses((code,), REVISION)
        self.assertEqual((witness.function, witness.argument, witness.expected, witness.alternative),
                         ("accept", 3, "accept", "reject"))
        self.assertEqual(witness.revision, REVISION)
        self.assertEqual((witness.changed_guard.line, witness.changed_guard.original,
                          witness.changed_guard.replacement), (2, "<=", "<"))
        self.assertEqual([(call.summary.function, call.arguments, call.result) for call in witness.reference_calls],
                         [("policy", (3, 2), True), ("accept", (3,), "accept")])
        self.assertEqual([item["start_line"] for item in witness.evidence_refs], [1, 3])

    def test_relative_import_cites_both_files_and_respects_short_circuiting(self):
        helper = source("pkg/guard.py", "def allowed(value):\n    return value < 2\n")
        caller = source("pkg/admission.py", """\
from .guard import allowed as capacity
def admit(value):
    valid = value >= 0
    return valid and capacity(value + 1)
""")
        witness, = composition_witnesses((caller, helper), REVISION)
        self.assertEqual((witness.argument, witness.expected, witness.alternative), (1, False, True))
        self.assertEqual({item["path"] for item in witness.evidence_refs}, {"pkg/admission.py", "pkg/guard.py"})
        self.assertEqual(witness.reference_calls[0].arguments, (2,))
        self.assertEqual(witness.changed_guard.source, helper)
        self.assertEqual(composition_witnesses((helper, caller), REVISION), (witness,))

    def test_unsupported_bindings_abstain(self):
        cases = (
            "def allow(x):\n    return x < 2\ndef entry(x):\n    return allow(x)\nallow = replacement\n",
            "def allow(x):\n    return x < 2\ndef entry(x):\n    if x == 99:\n        allow = x\n"
            "    return allow(x)\n",
            "def allow(x):\n    return x < 2\ndef entry(x):\n    return entry(x) or allow(x)\n",
            "def allow(x):\n    return remote.lookup(x) < 2\ndef entry(x):\n    return allow(x)\n",
            "def notify(x=external()):\n    return x\ndef allow(x):\n    return x < 2\n"
            "def entry(x):\n    return allow(x)\n",
            "def allow(x, x):\n    return x < 2\ndef entry(x):\n    return allow(x, x)\n",
        )
        for code in cases:
            with self.subTest(code=code):
                self.assertEqual(composition_witnesses((source("code.py", code),), REVISION), ())

    def test_import_ambiguity_and_package_initialization_abstain(self):
        helper = source("pkg/guard.py", "def allowed(value):\n    return value < 2\n")
        caller = source("pkg/admission.py", "from .guard import allowed\ndef admit(value):\n    return allowed(value)\n")
        for blocker in (source("pkg/__init__.py", "configure()\n"),
                        source("pkg/guard/__init__.py", "configure()\n")):
            with self.subTest(path=blocker.path):
                self.assertEqual(composition_witnesses((helper, caller, blocker), REVISION), ())
        self.assertEqual(composition_witnesses((caller, helper), "unpinned"), ())

    def test_unresolved_and_circular_module_dependencies_abstain(self):
        helper = source("pkg/helper.py", "from .caller import apply\ndef guard(x):\n    return x <= 12\n")
        caller = source("pkg/caller.py", "from .helper import guard\ndef apply(x):\n    return guard(x)\n")
        self.assertEqual(composition_witnesses((caller,), REVISION), ())
        self.assertEqual(composition_witnesses((caller, helper), REVISION), ())

    def test_annotation_binding_shadowing_abstains(self):
        code = source("guard.py", """\
def int(x):
    return x
def helper(x: int):
    return x < 4
def use(x):
    return helper(x)
""")
        self.assertEqual(composition_witnesses((code,), REVISION), ())

    def test_large_integer_intermediates_abstain(self):
        code = source("guard.py", """\
def helper(x):
    return x * 1000000000000 + 2 < 2
def accept(x):
    return helper(x + 1000000000000 + 1000000000000 + 1)
""")
        self.assertEqual(composition_witnesses((code,), REVISION), ())

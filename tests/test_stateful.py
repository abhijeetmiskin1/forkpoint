import ast
from itertools import product
import unittest
from unittest.mock import patch

from forkpoint.oracle import OracleResult, validate
from forkpoint.repository import Source
from forkpoint.semantics import UNKNOWN, compile_transitions
from forkpoint.stateful import (
    INITIAL_STATE_GUARDS, RESET_ON_FALLTHROUGH, SearchLimits,
    shortest_distinguishing, stateful_witnesses,
)


REVISION = "a" * 40
ROUTER = """INITIAL_STATE = 'socket'
def choose(route, size):
    if size >= 4096:
        return 'shared'
    if size <= 1024:
        return 'socket'
    return route
"""


class StatefulTest(unittest.TestCase):
    def test_threshold_witness_is_minimal_and_replayed(self):
        source = Source("router", "routing.py", ROUTER)
        witness, = stateful_witnesses(source, REVISION)
        self.assertIs(witness.hypothesis, RESET_ON_FALLTHROUGH)
        self.assertEqual(witness.events, (4096, 1025))
        self.assertEqual(witness.reference_trace, ("shared", "shared"))
        self.assertEqual(witness.alternative_trace, ("shared", "socket"))
        self.assertEqual(witness.isolated_expected, "socket")
        self.assertEqual(witness.oracle.status, "validated")
        self.assertEqual(witness.evidence_refs, (source.evidence(2, 7), source.evidence(1)))
        self.assertNotEqual(witness.identifier, stateful_witnesses(source, "b" * 40)[0].identifier)

        def observe(events, reset):
            route = "socket"
            for size in events:
                if size < 1025:
                    route = "socket"
                elif size > 4095:
                    route = "shared"
                elif reset:
                    route = "socket"
            return route

        for length in range(len(witness.events)):
            for path in product(witness.atom.alphabet, repeat=length):
                self.assertEqual(observe(path, False), observe(path, True))
        self.assertEqual(observe(witness.events, False), witness.expected)
        self.assertEqual(observe(witness.events, True), witness.alternative)

    def test_exact_event_domain_and_state_dependent_hypothesis(self):
        source = Source("turnstile", "machine.py", """INITIAL_STATE = False
EVENTS = (
    'pay', 'enter',
)
def step(opened, event):
    if event == 'pay':
        return True
    if event == 'enter' and opened == True:
        return None
    return False
""")
        witness, = stateful_witnesses(source, REVISION, alternatives=(INITIAL_STATE_GUARDS,))
        self.assertEqual(witness.events, ("pay", "enter"))
        self.assertEqual(witness.reference_trace, (True, None))
        self.assertEqual(witness.alternative_trace, (True, False))
        self.assertEqual(witness.isolated_expected, False)
        self.assertEqual(witness.evidence_refs[-1], source.evidence(2, 4))
        self.assertEqual(stateful_witnesses(source, REVISION, alternatives=(RESET_ON_FALLTHROUGH,)), [])

    def test_equivalent_and_meaningful_guard_changes(self):
        source = Source("router", "routing.py", ROUTER)
        original, = stateful_witnesses(source, REVISION)
        equivalent = ROUTER.replace("size >= 4096", "not size < 4096")
        lowered = ROUTER.replace("size >= 4096", "size >= 4084")
        eq, = stateful_witnesses(Source("router", "routing.py", equivalent), REVISION)
        changed, = stateful_witnesses(Source("router", "routing.py", lowered), REVISION)
        self.assertEqual((eq.events, eq.reference_trace), (original.events, original.reference_trace))
        self.assertEqual(changed.events[0], 4084)
        self.assertNotEqual(changed.events, original.events)

    def test_unsupported_transitions_abstain(self):
        for program in (
            ROUTER.replace("return route", "return external_lookup(route)"),
            ROUTER.replace("return route", "route = 'socket'"),
            ROUTER.replace("size >= 4096", "size >= THRESHOLD"),
            ROUTER.replace("INITIAL_STATE = 'socket'", "INITIAL_STATE = read_config()"),
            ROUTER + "\nINITIAL_STATE = 'shared'\n",
            ROUTER + "\nINITIAL_STATE += 'shared'\n",
            ROUTER + "\ndel INITIAL_STATE\n",
            ROUTER + "\nchoose = fallback\n",
            ROUTER + "\nEVENTS = [-1, 4096, 1025]\nEVENTS[0] = 1024\n",
            ROUTER.replace("def choose", "@decorator\ndef choose"),
            ROUTER.replace("if size >= 4096:", "if size >= 4096 and api.is_open():"),
        ):
            with self.subTest(program=program):
                source = Source("router", "routing.py", program)
                self.assertEqual(compile_transitions(source, REVISION), [])
                self.assertEqual(stateful_witnesses(source, REVISION), [])

    def test_gate_rejects_source_disagreement_and_unknown(self):
        source = Source("router", "routing.py", ROUTER)
        with patch("forkpoint.stateful.oracle.validate", return_value=OracleResult("unknown")):
            self.assertEqual(stateful_witnesses(source, REVISION), [])
        with patch("forkpoint.stateful.oracle.validate",
                   return_value=OracleResult("validated", trace=("socket", "socket"))):
            self.assertEqual(stateful_witnesses(source, REVISION), [])
        function = ast.parse("def step(s, e):\n    return external_lookup(e)\n").body[0]
        self.assertEqual(validate(function, False, (True,)).status, "unknown")

    def test_work_bounds_and_unknown_comparison(self):
        source = Source("router", "routing.py", ROUTER)
        self.assertEqual(stateful_witnesses(source, REVISION, limits=SearchLimits(max_depth=1)), [])
        self.assertEqual(stateful_witnesses(source, REVISION, limits=SearchLimits(max_steps=1)), [])
        found = shortest_distinguishing(None, (False, True), lambda s, e: UNKNOWN,
                                        lambda s, e: True)
        self.assertEqual(found.status, "no_witness_in_bounds")
        found = shortest_distinguishing(None, (True,), lambda s, e: None, lambda s, e: False)
        self.assertEqual((found.status, found.reference, found.alternative), ("found", None, False))


if __name__ == "__main__":
    unittest.main()

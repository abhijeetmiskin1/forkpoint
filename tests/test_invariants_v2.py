import unittest

from forkpoint.invariants import transition_idempotence
from forkpoint.repository import Source


class DuplicateEventTests(unittest.TestCase):
    def analyze(self, source):
        return transition_idempotence(Source("example", "state.py", source), "1" * 40)

    def test_reports_an_independently_known_duplicate_violation(self):
        finding, = self.analyze('''
INITIAL_STATE = "open"
EVENTS = ("close", "tick")

def transition(state, event):
    if event == "close":
        return "closed"
    if event == "tick" and state == "closed":
        return "processing"
    if event == "tick" and state == "processing":
        return "closed"
    return state
''')
        self.assertEqual(finding.status, "counterexample")
        self.assertEqual(finding.events, ("close", "tick", "tick"))
        self.assertEqual(finding.trace, ("closed", "processing", "closed"))
        self.assertEqual(len(finding.evidence), 3)

    def test_observed_and_unsupported_domains_stay_distinct(self):
        source = '''
INITIAL_STATE = "empty"
EVENTS = ("queue", "flush")

def transition(state, event):
    if event == "queue":
        return "full"
    if event == "flush":
        return "empty"
    return state
'''
        finding, = self.analyze(source)
        self.assertEqual((finding.status, finding.checks), ("observed_within_bounds", 4))
        absent, = self.analyze(source.replace('EVENTS = ("queue", "flush")', ""))
        self.assertEqual(absent.status, "unsupported_domain")
        self.assertEqual(self.analyze(source.replace('return "full"', 'return lookup(state)')), ())

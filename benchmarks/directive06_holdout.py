"""Independently authored finite-transition holdout for Directive 06."""

from .directive03_cases import Atom, Family, GUARDS, REFERENCE, RESET


VOTE = Atom(
    "certification", "unsigned", ("audit", "sign", "submit"), """\
INITIAL_STATE = "unsigned"
EVENTS = ("audit", "sign", "submit")

def certification(phase, action):
    if phase == "signed" and action == "submit":
        return "accepted"
    if action == "sign" and phase != "accepted":
        return "signed"
    return phase
""",
    {
        REFERENCE: {
            "unsigned": ("unsigned", "signed", "unsigned"),
            "signed": ("signed", "signed", "accepted"),
            "accepted": ("accepted", "accepted", "accepted"),
        },
        RESET: {
            "unsigned": ("unsigned", "signed", "unsigned"),
            "signed": ("unsigned", "signed", "accepted"),
            "accepted": ("unsigned", "unsigned", "unsigned"),
        },
        GUARDS: {
            "unsigned": ("unsigned", "signed", "unsigned"),
            "signed": ("signed", "signed", "signed"),
            "accepted": ("accepted", "signed", "accepted"),
        },
    },
)
COUNTER = Atom(
    "counterweight", 2, (-3, 0, 3), """\
INITIAL_STATE = 2
EVENTS = (-3, 0, 3)

def counterweight(current, signal):
    if signal == -3:
        return -3
    if signal == 3:
        return 3
    if signal == 0 and current < 0:
        return 0
    return current
""",
    {
        REFERENCE: {2: (-3, 2, 3), -3: (-3, 0, 3), 0: (-3, 0, 3), 3: (-3, 3, 3)},
        RESET: {2: (-3, 2, 3), -3: (-3, 0, 3), 0: (-3, 2, 3), 3: (-3, 2, 3)},
        GUARDS: {2: (-3, 2, 3), -3: (-3, -3, 3), 0: (-3, 0, 3), 3: (-3, 3, 3)},
    },
)
FLAG = Atom(
    "z_marker", False, ("park", "raise"), """\
INITIAL_STATE = False
EVENTS = ("park", "raise")

def z_marker(flag, command):
    if command == "raise":
        return True
    return flag
""",
    {
        REFERENCE: {False: (False, True), True: (True, True)},
        RESET: {False: (False, True), True: (False, True)},
    },
)
OPAQUE = Atom(
    "external_reservation", "open", ("lookup", "seal"), """\
INITIAL_STATE = "open"
EVENTS = ("lookup", "seal")

def external_reservation(current, action):
    if action == "lookup":
        return lookup_remote(current)
    return "closed"
""",
    {},
)

SEALED = (
    Family("certification_pipeline", "sealed", (VOTE, FLAG)),
    Family("counterweight_balancing", "sealed", (COUNTER,)),
    Family("external_reservation", "sealed", (OPAQUE,)),
)

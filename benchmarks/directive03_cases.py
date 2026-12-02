"""Independent code fixtures and hand-labeled transition tables for Directive 03."""

from dataclasses import dataclass
from typing import Mapping


Scalar = str | int | bool | None
REFERENCE = "RETAIN_STATE"
RESET = "RESET_ON_FALLTHROUGH"
GUARDS = "INITIAL_STATE_GUARDS"


@dataclass(frozen=True)
class Atom:
    function: str
    initial: Scalar
    alphabet: tuple[Scalar, ...]
    source: str
    outcomes: Mapping[str, Mapping[Scalar, tuple[Scalar, ...]]]

    @property
    def path(self):
        return f"{self.function}.py"

    def trace(self, model, sequence):
        table = self.outcomes[model]
        state = self.initial
        trace = []
        for event in sequence:
            state = table[state][self.alphabet.index(event)]
            trace.append(state)
        return tuple(trace)


@dataclass(frozen=True)
class Family:
    name: str
    partition: str
    atoms: tuple[Atom, ...]


LEASE = Atom(
    "assign_equipment", "stock", ("audit", "checkout", "return"), """\
INITIAL_STATE = "stock"
EVENTS = ("audit", "checkout", "return")

def assign_equipment(state, command):
    if command == "checkout":
        return "loaned"
    if command == "return" and state == "loaned":
        return "quarantine"
    if command == "return":
        return "stock"
    return state
""",
    {
        REFERENCE: {
            "stock": ("stock", "loaned", "stock"),
            "loaned": ("loaned", "loaned", "quarantine"),
            "quarantine": ("quarantine", "loaned", "stock"),
        },
        RESET: {
            "stock": ("stock", "loaned", "stock"),
            "loaned": ("stock", "loaned", "quarantine"),
            "quarantine": ("stock", "loaned", "stock"),
        },
        GUARDS: {
            "stock": ("stock", "loaned", "stock"),
            "loaned": ("loaned", "loaned", "stock"),
            "quarantine": ("quarantine", "loaned", "stock"),
        },
    },
)

APPROVAL = Atom(
    "grant_access", "public", ("inspect", "grant", "revoke"), """\
INITIAL_STATE = "public"
EVENTS = ("inspect", "grant", "revoke")

def grant_access(state, operation):
    if operation == "grant":
        return "privileged"
    if operation == "revoke":
        return "public"
    return state
""",
    {
        REFERENCE: {
            "public": ("public", "privileged", "public"),
            "privileged": ("privileged", "privileged", "public"),
        },
        RESET: {
            "public": ("public", "privileged", "public"),
            "privileged": ("public", "privileged", "public"),
        },
    },
)

ROLL_OUT = Atom(
    "rollout_phase", "stable", ("deploy", "heartbeat", "cancel"), """\
INITIAL_STATE = "stable"
EVENTS = ("deploy", "heartbeat", "cancel")

def rollout_phase(phase, operation):
    if operation == "deploy":
        return "canary"
    if operation == "cancel":
        return "stable"
    return phase
""",
    {
        REFERENCE: {
            "stable": ("canary", "stable", "stable"),
            "canary": ("canary", "canary", "stable"),
        },
        RESET: {
            "stable": ("canary", "stable", "stable"),
            "canary": ("canary", "stable", "stable"),
        },
    },
)

FENCE = Atom(
    "reservation_fence", 0, (-4, 0, 1, 3), """\
INITIAL_STATE = 0
EVENTS = (-4, 0, 1, 3)

def reservation_fence(level, tick):
    if tick < 0:
        return 0
    if tick == 1:
        return 1
    if tick == 3 and level >= 1:
        return 2
    if tick == 3:
        return 0
    return level
""",
    {
        REFERENCE: {0: (0, 0, 1, 0), 1: (0, 1, 1, 2), 2: (0, 2, 1, 2)},
        RESET: {0: (0, 0, 1, 0), 1: (0, 0, 1, 2), 2: (0, 0, 1, 2)},
        GUARDS: {0: (0, 0, 1, 0), 1: (0, 1, 1, 0), 2: (0, 2, 1, 0)},
    },
)

HOLD = Atom(
    "hold_window", "available", ("hold", "tick", "void"), """\
INITIAL_STATE = "available"
EVENTS = ("hold", "tick", "void")

def hold_window(window, signal):
    if signal == "hold":
        return "held"
    if signal == "void":
        return "available"
    return window
""",
    {
        REFERENCE: {
            "available": ("held", "available", "available"),
            "held": ("held", "held", "available"),
        },
        RESET: {
            "available": ("held", "available", "available"),
            "held": ("held", "available", "available"),
        },
    },
)

HISTORY = Atom(
    "retention_period", 2, (3, 4), """\
INITIAL_STATE = 2
EVENTS = (3, 4)

def retention_period(period, operation):
    if operation == 3:
        return 5
    return lookup_retention_period(period)
""",
    {},
)


DEVELOPMENT = (
    Family("equipment_service", "development", (LEASE, APPROVAL)),
    Family("deployment_controller", "development", (ROLL_OUT,)),
)
VALIDATION = (
    Family("reservation_service", "validation", (FENCE, HOLD)),
    Family("retention_service", "validation", (HISTORY,)),
)

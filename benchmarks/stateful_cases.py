"""Synthetic case sources and independently written observation tables.

The engine receives only the source statements and a synthetic revision identifier.
The lookup tables in this module are a separate benchmark oracle.
"""
from dataclasses import dataclass
from typing import Callable


@dataclass(frozen=True)
class Case:
    name: str
    partition: str
    source: str
    initial: str
    alphabet: tuple[int | str, ...]
    reference: Callable
    alternative: Callable
    expected_length: int


def route_matrix(state, event):
    rows = {
        "wire": ("wire", "wire", "relay"),
        "relay": ("wire", "relay", "relay"),
    }
    # The representative data set covers each equivalence class and its edges.
    if event in (-3, -2):
        return rows[state][0]
    if event in (-1, 0, 1, 6):
        return rows[state][1]
    if event in (7, 8):
        return rows[state][2]
    raise ValueError(f"unlabeled routing event {event!r}")


def route_stateless(state, event):
    return route_matrix("wire", event)


def pickup_matrix(state, event):
    return {
        "empty": {"credit": "credited", "collect": "declined"},
        "credited": {"credit": "credited", "collect": "delivered"},
        "delivered": {"credit": "credited", "collect": "declined"},
        "declined": {"credit": "credited", "collect": "declined"},
    }[state][event]


def pickup_without_history(state, event):
    return pickup_matrix("empty", event)


DEVELOPMENT = Case(
    "relay_router", "development", """\
INITIAL_STATE = "wire"
EVENTS = (-3, -2, -1, 0, 1, 6, 7, 8)

def next_route(previous, signal):
    if signal >= 7:
        return "relay"
    if signal <= -2:
        return "wire"
    return previous
""",
    "wire", (-3, -2, -1, 0, 1, 6, 7, 8), route_matrix, route_stateless, 2,
)

HOLDOUT = Case(
    "parcel_pickup", "holdout", """\
INITIAL_STATE = "empty"
EVENTS = ("collect", "credit")

def locker_result(previous, operation):
    if operation == "credit":
        return "credited"
    if operation == "collect" and previous == "credited":
        return "delivered"
    if operation == "collect":
        return "declined"
    return previous
""",
    "empty", ("collect", "credit"), pickup_matrix, pickup_without_history, 2,
)

UNSUPPORTED_SOURCE = """\
INITIAL_STATE = "empty"
EVENTS = ("collect", "credit")

def decide(previous, operation):
    if operation == "credit":
        return lookup_registration(previous)
    return previous
"""

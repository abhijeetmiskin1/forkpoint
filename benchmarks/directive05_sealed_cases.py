"""New sealed fixture sources and independent finite response tables."""

from .directive03_cases import Atom, Family, GUARDS, REFERENCE, RESET


SENSOR = Atom(
    "a_debounce", "idle", ("clear", "sample", "tick"), """\
INITIAL_STATE = "idle"
EVENTS = ("clear", "sample", "tick")

def a_debounce(state, event):
    if event == "sample" and state == "queued":
        return "active"
    if event == "sample":
        return "queued"
    if event == "tick" and state == "active":
        return "armed"
    if event == "clear":
        return "idle"
    return state
""",
    {
        REFERENCE: {"idle": ("idle", "queued", "idle"),
                    "armed": ("idle", "queued", "armed"),
                    "queued": ("idle", "active", "queued"),
                    "active": ("idle", "queued", "armed")},
        GUARDS: {"idle": ("idle", "queued", "idle"),
                 "armed": ("idle", "queued", "armed"),
                 "queued": ("idle", "queued", "queued"),
                 "active": ("idle", "queued", "active")},
        RESET: {"idle": ("idle", "queued", "idle"),
                "armed": ("idle", "queued", "idle"),
                "queued": ("idle", "active", "idle"),
                "active": ("idle", "queued", "armed")},
    },
)
BUFFER = Atom(
    "z_dispatch", False, (False, True), """\
INITIAL_STATE = False
EVENTS = (False, True)

def z_dispatch(state, event):
    if event:
        return True
    return state
""",
    {REFERENCE: {False: (False, True), True: (True, True)},
     RESET: {False: (False, True), True: (False, True)}},
)
COST = Atom(
    "cooldown", 3, (-2, 0, 1, 4), """\
INITIAL_STATE = 3
EVENTS = (-2, 0, 1, 4)

def cooldown(state, event):
    if event == -2:
        return 1
    if event == 4:
        return 3
    return state
""",
    {REFERENCE: {3: (1, 3, 3, 3), 1: (1, 1, 1, 3)},
     RESET: {3: (1, 3, 3, 3), 1: (1, 3, 3, 3)}},
)
OUTSIDE = Atom(
    "carbon_enrichment", 0, ("seed", "refresh"), """\
INITIAL_STATE = 0
EVENTS = ("seed", "refresh")

def carbon_enrichment(state, event):
    if event == "seed":
        return 1
    return environmental_lookup(state)
""",
    {},
)

SEALED = (
    Family("air_quality_sampling", "sealed", (SENSOR, BUFFER)),
    Family("equipment_cooldown", "sealed", (COST,)),
    Family("remote_environmental_lookup", "sealed", (OUTSIDE,)),
)

"""Hand-labeled Directive 03 cases authored after the 31c86cb policy freeze."""

from .directive03_cases import Atom, Family, GUARDS, REFERENCE, RESET


CHECKPOINT = Atom(
    "checkpoint", None, (False, True), """\
INITIAL_STATE = None
EVENTS = (False, True)

def checkpoint(state, accepted):
    if accepted and state == None:
        return False
    if accepted and state == False:
        return True
    if not accepted:
        return state
    return True
""",
    {
        REFERENCE: {None: (None, False), False: (False, True), True: (True, True)},
        RESET: {None: (None, False), False: (None, True), True: (None, True)},
        GUARDS: {None: (None, False), False: (False, False), True: (True, False)},
    },
)

SPOOL = Atom(
    "advance_print_job", "received", ("stage", "seal", "inspect"), """\
INITIAL_STATE = "received"
EVENTS = ("stage", "seal", "inspect")

def advance_print_job(current, signal):
    if signal == "stage" and current == "received":
        return "staging"
    if signal == "stage" and current == "staging":
        return "verified"
    if signal == "seal" and current == "verified":
        return "sealed"
    if signal == "inspect":
        return current
    return current
""",
    {
        REFERENCE: {
            "received": ("staging", "received", "received"),
            "staging": ("verified", "staging", "staging"),
            "verified": ("verified", "sealed", "verified"),
            "sealed": ("sealed", "sealed", "sealed"),
        },
        RESET: {
            "received": ("staging", "received", "received"),
            "staging": ("verified", "received", "received"),
            "verified": ("received", "sealed", "received"),
            "sealed": ("received", "received", "received"),
        },
        GUARDS: {
            "received": ("staging", "received", "received"),
            "staging": ("staging", "staging", "staging"),
            "verified": ("staging", "verified", "verified"),
            "sealed": ("staging", "sealed", "sealed"),
        },
    },
)

STREAM = Atom(
    "batch_gate", "closed", ("open", "refresh"), """\
INITIAL_STATE = "closed"
EVENTS = ("open", "refresh")

def batch_gate(state, signal):
    for operation in derive_live_batch(signal):
        if operation == "open":
            state = "open"
    return state
""",
    {},
)

SEALED = (
    Family("checkpoint_admission", "sealed", (CHECKPOINT,)),
    Family("document_spool", "sealed", (SPOOL,)),
    Family("externally_driven_batch", "sealed", (STREAM,)),
)

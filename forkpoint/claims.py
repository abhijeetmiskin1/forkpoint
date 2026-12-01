"""Bounded extraction of technical propositions from answers to known questions."""

from dataclasses import dataclass
import re

from .witness import Scalar, prediction


@dataclass(frozen=True)
class CandidateProposition:
    subject: str
    kind: str
    quote: str
    interpretations: tuple[Scalar, ...]
    assumption: str


_BRANCH_ANSWERS = {
    True: re.compile(r"(?:yes|true|(?:the )?branch (?:runs|is taken)|it (?:runs|does))", re.I),
    False: re.compile(r"(?:no|false|(?:the )?branch (?:does not run|doesn't run|is not taken|isn't taken)"
                      r"|it (?:does not|doesn't)(?: run)?)", re.I),
}
_VALUE_PREFIX = re.compile(
    r"(?:(?:(?:it|the (?:function|body)) returns?|(?:the )?(?:final |resulting |next )?state is"
    r"|it (?:ends(?: up)?|remains|stays) (?:in|at))\s+)?(.+)", re.I
)
_STATE_POLICIES = {
    "retain": re.compile(
        r"(?:it |the function )?(?:(?:keeps?|retains?|returns?|preserves?) "
        r"(?:(?:the |its )?(?:current|previous) state|state unchanged)"
        r"|(?:leaves?|leaving) (?:the |its )?state unchanged|(?:stays?|remains?) in the (?:current|same) state"
        r"|(?:the )?(?:current|previous|carried) state|(?:the )?state (?:stays|remains) (?:the same|unchanged))",
        re.I,
    ),
    "reset": re.compile(
        r"(?:it |the function )?(?:returns? (?:to )?|resets?(?: to)? |(?:uses?|defaults? to) )?"
        r"(?:(?:the |its )?(?:initial|original|starting|default) state)",
        re.I,
    ),
    "initial_guards": re.compile(
        r"(?:it )?(?:uses?|checks?|reads?|compares?) (?:only )?(?:the )?"
        r"(?:initial|starting) state (?:for|in) (?:the |all )?(?:guards?|conditions?|checks?)",
        re.I,
    ),
}
_UNCERTAIN = re.compile(r"(?:not sure|unsure|maybe|it depends|either .+ or .+)", re.I)


def _text(answer):
    quote = answer.strip()
    if not quote or len(quote) > 320 or len(quote.splitlines()) != 1:
        return None
    return quote, quote.rstrip(".!?").replace("’", "'").strip()


def _alternatives(text):
    split = re.fullmatch(r"(?:either\s+)?(.+?)\s+or\s+(.+)", text, re.I)
    return (split[1], split[2]) if split else (text,)


def outcome(answer, subject, expected, alternative, *, branch=False, sequence=False):
    """Extract values only within grammars anchored to the asked observation."""
    parts = _text(answer)
    if parts is None:
        return None
    quote, text = parts
    assumption = "Given the initial state and ordered events." if sequence else "Given the stated input."
    whole = _outcome_value(text, expected, alternative, branch=branch, sequence=sequence)
    values = [whole] if whole is not None else []
    if whole is None and len(alternatives := _alternatives(text)) > 1:
        for interpretation in alternatives:
            value = _outcome_value(interpretation, expected, alternative, branch=branch, sequence=sequence)
            if value is None:
                values.clear()
                break
            if value not in values:
                values.append(value)
    if values:
        return CandidateProposition(subject, "outcome", quote, tuple(value[1] for value in values), assumption)
    if _UNCERTAIN.search(text):
        return CandidateProposition(subject, "outcome", quote, (), assumption)
    return None


def _outcome_value(text, expected, alternative, *, branch, sequence):
    if branch:
        for flag, pattern in _BRANCH_ANSWERS.items():
            if pattern.fullmatch(text):
                return bool, flag
        return None
    match = _VALUE_PREFIX.fullmatch(text)
    if match is None:
        return None
    value = match[1].strip()
    literal = prediction(value)
    if literal is not None:
        return literal
    if sequence:
        for option in (expected, alternative):
            if type(option) is str and value == option:
                return str, option
    return None


def state_policy(answer, subject, *, initial_guard=False):
    parts = _text(answer)
    if parts is None:
        return None
    quote, text = parts
    if initial_guard:
        pattern = re.compile(
            r"(?:it )?(?:(?:uses?|checks?|reads?|compares?) (?:only )?)?(?:the )?"
            r"(?:current|updated|previous|carried) state"
            r"(?: (?:for|in) (?:the |all )?(?:guards?|conditions?|checks?))?",
            re.I,
        )
        policies = {"retain": pattern, "initial_guards": _STATE_POLICIES["initial_guards"],
                    "reset": _STATE_POLICIES["reset"]}
        assumption = "A guard refers to the carried state."
    else:
        policies = {name: pattern for name, pattern in _STATE_POLICIES.items() if name != "initial_guards"}
        assumption = "The function follows a path that returns an existing state."
    values = []
    for interpretation in _alternatives(text):
        matched = next((name for name, pattern in policies.items() if pattern.fullmatch(interpretation)), None)
        if initial_guard and matched == "reset":
            matched = "initial_guards"
        if matched is None:
            values.clear()
            break
        if matched not in values:
            values.append(matched)
    if values or _UNCERTAIN.search(text):
        return CandidateProposition(subject, "state_policy", quote, tuple(values), assumption)
    return None

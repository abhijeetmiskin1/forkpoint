"""Bounded extraction of technical propositions from answers to known questions."""

import ast
from dataclasses import dataclass
import operator
import re

from .witness import REVERSED, Scalar, prediction


@dataclass(frozen=True)
class CandidateProposition:
    subject: str
    kind: str
    quote: str
    interpretations: tuple[Scalar, ...]
    assumption: str


@dataclass(frozen=True)
class AnswerParts:
    outcome: CandidateProposition | None
    explanation: str | None = None


@dataclass(frozen=True)
class ComparisonProposal:
    comparison: str
    boundary: int
    quote: str


_BRANCH_ANSWERS = {
    True: re.compile(r"(?:yes|yeah|true|(?:the )?branch (?:runs|executes|is taken)"
                     r"|(?:it|the branch) (?:will run|runs|does|executes|is executed))", re.I),
    False: re.compile(r"(?:no|nope|false|(?:the )?branch (?:does not run|doesn't run|is not taken|isn't taken)"
                      r"|(?:it|the branch) (?:does not|doesn't|will not|won't)(?: run| execute)?"
                      r"|(?:it|the branch) (?:is skipped|is not executed))", re.I),
}
_VALUE_PREFIX = re.compile(
    r"(?:(?:(?:it|the (?:function|body)) returns?|(?:the )?(?:final |resulting |next )?state is"
    r"|it (?:ends(?: up)?|remains|stays) (?:in|at|on)|it (?:finishes|ends) as)\s+)?(.+)", re.I
)
_STATE_POLICIES = {
    "retain": re.compile(
        r"(?:it |the function )?(?:(?:keeps?|retains?|returns?|preserves?) "
        r"(?:(?:the |its )?(?:current|previous) state|state unchanged)"
        r"|(?:leaves?|leaving) (?:the |its )?state unchanged|(?:stays?|remains?) in the (?:current|same) state"
        r"|(?:the )?(?:current|previous|carried) state|(?:the )?state (?:stays|remains) (?:the same|unchanged)"
        r"|(?:hangs? on to|hangs? onto|holds? on to|keeps?|preserves?) "
        r"(?:(?:the )?(?:old|carried|earlier|prior) (?:state|value|result)"
        r"|(?:its|the) (?:earlier|previous) (?:result|value)|whatever route was chosen previously))",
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
_CONDITIONAL = re.compile(r"\b(?:if|unless|provided(?: that)?|assuming|except(?: when)?|"
                          r"only when|depending on|might|could|possibly|maybe)\b", re.I)
_EXPLANATION = re.compile(r"(.+?)\s*,?\s+(?:because|since|given that)\s+(.+)", re.I | re.S)
_GUARD_TRUTH = re.compile(
    r"(?:the (?:guard|comparison) )?`?([\w-]+\s*(?:<=|>=|<|>)\s*[\w-]+)`?"
    r"\s+(?:is|evaluates to|becomes)\s+(true|false)", re.I,
)
_ARITHMETIC = {ast.Add: operator.add, ast.Sub: operator.sub, ast.Mult: operator.mul}
_MAX_NUMBER = 10**12


def _number(node):
    if isinstance(node, ast.Constant) and type(node.value) is int:
        value = node.value
    elif isinstance(node, ast.UnaryOp) and isinstance(node.op, (ast.UAdd, ast.USub)):
        value = _number(node.operand)
        value = value if isinstance(node.op, ast.UAdd) else -value
    elif isinstance(node, ast.BinOp) and type(node.op) in _ARITHMETIC:
        value = _ARITHMETIC[type(node.op)](_number(node.left), _number(node.right))
    else:
        raise ValueError("Unsupported integer expression")
    if abs(value) > _MAX_NUMBER:
        raise ValueError("Integer expression exceeds the supported domain")
    return value


def _integer_expression(value):
    value = value.strip("`")
    if len(value) > 50 or not re.fullmatch(r"[0-9()+* \t-]+", value):
        return None
    try:
        node = ast.parse(value.strip(), mode="eval").body
        if sum(1 for _ in ast.walk(node)) <= 24:
            return int, _number(node)
    except (SyntaxError, ValueError, RecursionError):
        pass
    return None


def _text(answer):
    quote = answer.strip()
    if not quote or len(quote) > 320 or len(quote.splitlines()) != 1:
        return None
    return quote, quote.rstrip(".!?").strip()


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
    if not values and branch:
        comma = text.split(",", 1)
        if len(comma) == 2:
            left = _outcome_value(comma[0], expected, alternative, branch=True, sequence=False)
            right = _outcome_value(comma[1].strip(), expected, alternative, branch=True, sequence=False)
            if left is not None and right is not None:
                values = [left] if left == right else [left, right]
    if values:
        return CandidateProposition(subject, "outcome", quote, tuple(value[1] for value in values), assumption)
    if _UNCERTAIN.search(text):
        return CandidateProposition(subject, "outcome", quote, (), assumption)
    return None


def _outcome_value(text, expected, alternative, *, branch, sequence):
    if branch:
        text = " ".join(text.replace("’", "'").split())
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
    if type(expected) is int and (expression := _integer_expression(value)) is not None:
        return expression
    if sequence:
        for option in (expected, alternative):
            if type(option) is str and value == option:
                return str, option
        for pattern in (r"After the (?:earlier|previous|prior) events?, (.+?) is still active",
                        r"(.+?) (?:is still active|is the final state)"):
            match = re.fullmatch(pattern, text, re.I)
            if match and match[1] in (expected, alternative):
                return str, match[1]
    return None


def outcome_with_reason(answer, subject, expected, alternative, *, branch=False, sequence=False):
    """Read an explicit outcome separately from a grounded or unsupported explanation."""
    result = outcome(answer, subject, expected, alternative, branch=branch, sequence=sequence)
    if result and result.interpretations:
        return AnswerParts(result)
    if len(answer) > 420 or not (split := _EXPLANATION.fullmatch(answer.strip())):
        return AnswerParts(result)
    if _CONDITIONAL.search(split[1]) or _CONDITIONAL.search(split[2]):
        return AnswerParts(result)
    result = outcome(split[1].rstrip(" ,"), subject, expected, alternative,
                     branch=branch, sequence=sequence)
    return AnswerParts(result, split[2].strip()) if result and len(result.interpretations) == 1 else AnswerParts(None)


def guard_reason(explanation, subject, witness):
    """Resolve an explicitly asserted truth value for the committed guard at this input."""
    parsed = _text(explanation)
    if not parsed or not (match := _GUARD_TRUTH.fullmatch(parsed[1])):
        return None
    if witness.check_guard(match[1]) is not True:
        return None
    expected = witness.comparison in {"<=", ">="}
    truth = match[2].lower() == "true"
    return CandidateProposition(
        subject, "guard_truth", parsed[0], (truth == expected,), "The stated boundary input."
    )


def comparison_proposal(answer, variable):
    parsed = _text(answer)
    if not parsed:
        return None
    quote, text = parsed
    text = re.sub(r"^(?:use|replace (?:it|the guard) with)\s+", "", text, flags=re.I).strip("`")
    match = re.fullmatch(r"(.+?)\s*(<=|>=|<|>)\s*(.+)", text)
    if match is None:
        return None
    left, comparison, right = (part.strip() for part in match.groups())
    if right == variable:
        left, right = right, left
        comparison = REVERSED[comparison]
    value = _integer_expression(right)
    if left == variable and value is not None:
        return ComparisonProposal(comparison, value[1], quote)
    return None


def state_policy(answer, subject, *, initial_guard=False):
    parts = _text(answer)
    if parts is None:
        return None
    quote, text = parts
    if initial_guard:
        pattern = re.compile(
            r"(?:it )?(?:(?:uses?|checks?|reads?|compares?) (?:only )?)?(?:the )?"
            r"(?:(?:current|updated|previous|carried) state|(?:latest|current) carried value)"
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

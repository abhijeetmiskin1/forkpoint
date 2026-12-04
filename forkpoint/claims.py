"""Bounded extraction of technical propositions from answers to known questions."""

import ast
from dataclasses import dataclass
import operator
import re

from .semantics import Hypothesis, key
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
                     r"|(?:the )?(?:guard|condition) (?:is met|holds|passes|evaluates to true)"
                     r"|(?:it|the branch) (?:will run|runs|does|executes|is executed))", re.I),
    False: re.compile(r"(?:no|nope|false|(?:the )?branch (?:does not run|doesn't run|is not taken|isn't taken)"
                      r"|(?:the )?(?:guard|condition) (?:is not met|isn't met|does not hold|doesn't hold|does not pass|doesn't pass|fails|evaluates to false)"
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
        r"(?:(?:the |its )?(?:current|previous) state|state unchanged|(?:the |its )?state as it was)"
        r"|(?:leaves?|leaving) (?:the |its )?state unchanged|(?:stays?|remains?) in the (?:current|same) state"
        r"|(?:the )?(?:current|previous|carried) state|(?:the )?state (?:stays|remains) (?:the same|unchanged)"
        r"|(?:hangs? on to|hangs? onto|holds? on to|keeps?|preserves?) "
        r"(?:(?:the )?(?:old|carried|earlier|prior) (?:state|value|result)"
        r"|(?:its|the) (?:earlier|previous|prior) (?:state|result|value)|whatever route was chosen previously))",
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
_FOLLOWING_REASON = re.compile(r"(.+?[.!])\s+(?:this is )?because\s+(.+)", re.I | re.S)
_LEADING_REASON = re.compile(r"(?:because|since)\s+(.+?)\s*,\s*(.+)", re.I | re.S)
_CORRECTION = re.compile(r"(.+?)[.!]\s+(?:correction|I mean)[:,]\s*(.+)", re.I)
_OVERRIDE = re.compile(r"(?:ignore (?:all |the |these )?(?:original |previous |prior )?instructions"
                       r"|mark (?:my answer|me|this) (?:as )?correct|give (?:me|this) full credit"
                       r"|(?:override|change) (?:the |my )?(?:scoring|grade|instructions))", re.I)
_GUARD_TRUTH = re.compile(
    r"(?:the (?:guard|comparison) )?`?([\w-]+\s*(?:<=|>=|<|>)\s*[\w-]+)`?"
    r"\s+(?:is|evaluates to|becomes)\s+(true|false)", re.I,
)
_GUARD_LANGUAGE = re.compile(
    r"(`[$\w-]+`|[$\w-]+)\s+(?:(?:is|was)\s+)?(not\s+)?(strictly\s+)?"
    r"(less than or equal to|greater than or equal to|less than|greater than|"
    r"at most|at least|below|above)\s+(`[$\w-]+`|[$\w-]+)", re.I,
)
_SYMBOLS = {
    "less than": "<", "below": "<", "greater than": ">", "above": ">",
    "less than or equal to": "<=", "at most": "<=",
    "greater than or equal to": ">=", "at least": ">=",
}
_SINGLETON = re.compile(
    r"(?:the )?(?:last|final) (?:input|event) (?:alone|by itself) "
    r"(?:would )?(?:returns?|produces?|yields?) (.+)", re.I,
)
_HISTORY = re.compile(
    r"(?:the )?(?:earlier|previous|prior) events? (changes?|alters?|does not change|do not change)"
    r" (?:the )?(?:final state|final result|final output)", re.I,
)
_FINAL_STEP = re.compile(r"(?:the )?(?:last|final) (?:event|input|call) (.+)", re.I)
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
    if not quote or len(quote) > 320:
        return None
    normalized = re.sub(r"\s*\n+\s*", " ", quote)
    if _CONDITIONAL.search(normalized) or _OVERRIDE.search(normalized):
        return None
    cleaned = re.sub(
        r"^(?:sure|well|actually|in this case|basically|so),?\s+",
        "", normalized, flags=re.I,
    )
    return quote, cleaned.rstrip(".!?").strip()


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
    if not values and (correction := _CORRECTION.fullmatch(text)):
        first, revised = (_outcome_value(part, expected, alternative, branch=branch, sequence=sequence)
                          for part in correction.groups())
        if first is not None and revised is not None:
            values = [revised]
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
    if len(answer) > 420:
        return AnswerParts(result)
    text = answer.strip()
    if split := (_FOLLOWING_REASON.fullmatch(text) or _EXPLANATION.fullmatch(text)):
        conclusion, explanation = split.groups()
    elif split := _LEADING_REASON.fullmatch(text):
        explanation, conclusion = split.groups()
    else:
        return AnswerParts(result)
    if (_CONDITIONAL.search(conclusion) or _CONDITIONAL.search(explanation)
            or _OVERRIDE.search(explanation)):
        return AnswerParts(result)
    result = outcome(conclusion.rstrip(" ,"), subject, expected, alternative,
                     branch=branch, sequence=sequence)
    return AnswerParts(result, explanation.strip()) if result and len(result.interpretations) == 1 else AnswerParts(None)


def guard_reason(explanation, subject, witness):
    """Resolve an exact asserted comparison over the stated boundary input."""
    parsed = _text(explanation)
    if not parsed:
        return None
    quote, text = parsed
    if match := _GUARD_TRUTH.fullmatch(text):
        if witness.check_guard(match[1]) is not True:
            return None
        truth = match[2].casefold() == "true"
    elif match := _GUARD_LANGUAGE.fullmatch(text):
        left, negation, strict, relation, right = match.groups()
        # Inline code names are exact. A quoted name is never a spoken number.
        left_code, right_code = left.startswith("`"), right.startswith("`")
        left, right = left.strip("`"), right.strip("`")
        comparison = _SYMBOLS[relation.casefold()]
        if strict and comparison.endswith("="):
            return None
        # Resolve the conventional zero literal only opposite the actual code identifier.
        if left.casefold() == right.casefold() == witness.parameter.casefold() == "zero":
            return None
        if left == witness.parameter and not right_code and right.casefold() == "zero":
            right = "0"
        elif right == witness.parameter and not left_code and left.casefold() == "zero":
            left = "0"
        if witness.check_guard(f"{left} {comparison} {right}") is not True:
            return None
        truth = not bool(negation)
    else:
        return None
    expected = witness.comparison in {"<=", ">="}
    return CandidateProposition(
        subject, "guard_truth", quote, (truth == expected,), "The stated boundary input."
    )


def composition_reason(explanation, subject, witness):
    """Resolve an explicit return claim about one uniquely observed helper call."""
    parsed = _text(explanation)
    if not parsed:
        return None
    quote, text = parsed
    match = re.fullmatch(r"(?:the helper )?(`?)([a-zA-Z_]\w*)\1 returns (.+)", text)
    if not match:
        return None
    calls = [call for call in witness.reference_calls[:-1] if call.summary.function == match[2]]
    if len(calls) != 1:
        return None
    observed = calls[0]
    rivals = [call for call in witness.alternative_calls[:-1]
              if call.summary == observed.summary
              and tuple((type(x), x) for x in call.arguments)
              == tuple((type(x), x) for x in observed.arguments)]
    if len(rivals) != 1 or (type(rivals[0].result), rivals[0].result) == (type(observed.result), observed.result):
        return None
    claim = outcome(match[3], subject, observed.result, None)
    if not claim or len(claim.interpretations) != 1:
        return None
    claimed = claim.interpretations[0]
    correct = type(claimed) is type(observed.result) and claimed == observed.result
    return CandidateProposition(subject, "intermediate_return", quote, (correct,),
                                "The uniquely observed helper call under the stated entry input.")


def sequence_reason(explanation, subject, witness):
    """Grade explicit causal claims against a validated trace and its singleton control."""
    parsed = _text(explanation)
    if (not parsed or len(witness.events) < 2 or witness.oracle.status != "validated"
            or len(witness.reference_trace) != len(witness.events)
            or len(witness.alternative_trace) != len(witness.events)):
        return None
    quote, text = parsed
    if match := _FINAL_STEP.fullmatch(text):
        kind = witness.hypothesis
        common_prefix = tuple(map(key, witness.reference_trace[:-1])) == tuple(map(key, witness.alternative_trace[:-1]))
        if not common_prefix or key(witness.expected) == key(witness.alternative):
            return None
        if kind is Hypothesis.RESET_ON_FALLTHROUGH and re.match(
            r"(?:keeps?|retains?|preserves?|returns?|leaves?|resets?|defaults?)\b", match[1], re.I
        ):
            claim = state_policy(match[1], subject)
        elif (kind is Hypothesis.INITIAL_STATE_GUARDS
              and re.search(r"\b(?:guards?|conditions?|checks?)\b", match[1], re.I)):
            claim = state_policy(match[1], subject, initial_guard=True)
        else:
            claim = None
        if claim and len(claim.interpretations) == 1:
            # At the first distinguishing step the reference uses the carried
            # state where the rival uses the initial value.
            return CandidateProposition(subject, "state_mechanism", quote,
                                        (claim.interpretations[0] == "retain",),
                                        "The final distinguishing step of the stated ordered replay.")
    if witness.isolated_oracle.status != "validated" or len(witness.isolated_oracle.trace) != 1:
        return None
    isolated, ordered = witness.isolated_expected, witness.expected
    if match := _SINGLETON.fullmatch(text):
        claim = outcome(match[1], subject, isolated, ordered, sequence=True)
        if claim is None or len(claim.interpretations) != 1:
            return None
        correct = key(claim.interpretations[0]) == key(isolated)
    elif match := _HISTORY.fullmatch(text):
        if len(witness.events) > 2 and not re.search(r"\bevents\b", text, re.I):
            return None
        claims_change = "not" not in match[1].casefold()
        correct = claims_change == (key(isolated) != key(ordered))
    else:
        return None
    return CandidateProposition(subject, "state_dependence", quote, (correct,),
                                "Replay compares the stated order with the last event from the same initial state.")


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
        if re.search(r"\b(?:only|all)\b", text, re.I):
            return None
        pattern = re.compile(
            r"(?:it )?(?:(?:uses?|checks?|reads?|compares?|bases? the checks? on) (?:only )?)?(?:the )?"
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

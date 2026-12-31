"""Validate small non-Python guard fragments under explicit primitive types."""

from collections import Counter
from dataclasses import dataclass
from pathlib import PurePosixPath
import re

from .cache import ANALYSIS_CACHE
from .repository import Source
from .semantics import Comparison, Field, Operator
from .witness import REVERSED, Witness


_LANGUAGES = {
    ".js": "JavaScript", ".mjs": "JavaScript", ".cjs": "JavaScript",
    ".ts": "TypeScript", ".java": "Java", ".c": "C",
    ".go": "Go", ".rs": "Rust",
}
_JS = {"JavaScript", "TypeScript"}
_TOKEN = re.compile(r"[A-Za-z_$][A-Za-z0-9_$]*|[0-9][A-Za-z0-9_$]*|<=|>=|=>|\?\.|\|\||\S")
_IDENTIFIER = re.compile(r"[A-Za-z_$][A-Za-z0-9_$]*\Z")
_DECIMAL = re.compile(r"(?:0|[1-9][0-9]{0,15})\Z")
_RELATIONS = frozenset(REVERSED)
_MAX_SOURCE_BYTES = 64 * 1024
_MAX_WITNESSES = 32
_C_RETURN_TYPES = frozenset({"void", "int", "char", "long", "short", "float", "double",
                             "signed", "unsigned", "_Bool"})
_RESERVED_OPERANDS = frozenset({"true", "false", "null", "undefined", "NaN", "Infinity",
                                "if", "else", "for", "while", "return", "this", "super"})


@dataclass(frozen=True)
class LanguageWitness(Witness):
    language: str = ""
    domain: str = ""

    @property
    def predicate(self):
        return Comparison(Field.EVENT, Operator(self.comparison), self.argument)

    @property
    def assumptions(self):
        scope = ("The cited guard is reached and its local variable has the stated value."
                 if self.branch_only else
                 "Evaluate the cited function body with the stated parameter value.")
        return (f"The variable is {self.domain}.", scope,
                "This local result does not establish caller behavior or reachability.")

    def question(self, project):
        if not self.branch_only:
            return (f"In {project}, what does the {self.language} function body `{self.function}` "
                    f"at line {self.start} of `{self.source.path}` return when `{self.parameter}` is "
                    f"{self.argument} as {self.domain}?")
        return (f"In {project}, if execution reaches the {self.language} guard on line {self.start} "
                f"of `{self.source.path}` with `{self.parameter}` equal to {self.argument} "
                f"as {self.domain}, is the if branch taken?")

    def check_guard(self, answer):
        if len(answer) > 192 or "\n" in answer:
            return None
        condition = answer.rstrip(".").strip().strip("`")
        if condition.startswith("if (") and condition.endswith(")"):
            condition = condition[4:-1]
        try:
            comparison = _comparison([token.text for token in _lex(condition, self.language)])
        except Unlexable:
            return None
        if comparison and comparison[0] == self.parameter:
            return comparison[1:] == (self.comparison, self.argument)
        return None


@dataclass(frozen=True)
class SafeIntegerMemberWitness(LanguageWitness):
    @property
    def assumptions(self):
        return super().assumptions + (
            "Number.isSafeInteger is the standard builtin and both reads produce the same primitive value.",
        )

    def question(self, project):
        return (
            f"In {project}, if execution reaches the {self.language} guard on line {self.start} "
            f"of `{self.source.path}`, both reads of `{self.parameter}` yield {self.argument}, "
            "and `Number.isSafeInteger` is the standard builtin, is the if branch taken?"
        )

    def check_guard(self, answer):
        if len(answer) > 192 or "\n" in answer:
            return None
        condition = answer.rstrip(".").strip().strip("`")
        if condition.startswith("if (") and condition.endswith(")"):
            condition = condition[4:-1]
        try:
            checked = _safe_integer_member([token.text for token in _lex(condition, self.language)])
        except Unlexable:
            return None
        if checked and checked[0] == self.parameter:
            return checked[1:] == (self.comparison, self.argument)
        return None


class Unlexable(ValueError):
    pass


@dataclass(frozen=True)
class Token:
    text: str
    line: int


@dataclass(frozen=True)
class FunctionScope:
    name: str
    opening: int
    parameters: frozenset[str]
    return_type: str | None


def _quoted(text, position, quote):
    cursor = position + len(quote)
    while cursor < len(text):
        if text.startswith(quote, cursor):
            return cursor + len(quote)
        if text[cursor] == "\\":
            cursor += 2
            continue
        if quote == "`" and text.startswith("${", cursor):
            raise Unlexable("interpolated template literal")
        if text[cursor] == "\n" and quote in {"'", '"'}:
            raise Unlexable("unclosed single-line literal")
        cursor += 1
    raise Unlexable("unterminated literal")


def _lex(text, language):
    # Java Unicode escapes and C translation phases can change the lexical structure even in comments.
    if any(marker in text for marker in ("\r", "\u2028", "\u2029", "\0", "\ufeff")):
        raise Unlexable("unmodeled line or translation character")
    if language == "Java" and "\\u" in text:
        raise Unlexable("Java pre-lexical Unicode translation")
    if language == "C" and any(marker in text for marker in ("#", "%:", "<%", "%>", "<:", ":>", "??", "\\\n")):
        raise Unlexable("C translation syntax including directive, digraph or line splice")
    if language in _JS and any(marker in text for marker in ("<!--", "-->", "#!")):
        raise Unlexable("unmodeled JavaScript comment syntax")

    cursor, line = 0, 1
    tokens = []
    while cursor < len(text):
        character = text[cursor]
        if character.isspace():
            line += character == "\n"
            cursor += 1
            continue
        if text.startswith("//", cursor):
            end = text.find("\n", cursor + 2)
            cursor = len(text) if end == -1 else end
            continue
        if text.startswith("/*", cursor):
            end = text.find("*/", cursor + 2)
            if end == -1:
                raise Unlexable("unclosed block comment")
            line += text.count("\n", cursor, end + 2)
            cursor = end + 2
            continue
        if language in _JS and character == "/":
            # Distinguishing JavaScript division and regexp literals requires parser state.
            raise Unlexable("ambiguous JavaScript slash")
        if character in {"'", '"', "`"}:
            if character == "`" and language not in _JS:
                raise Unlexable("unexpected backtick")
            quote = '"""' if language == "Java" and text.startswith('"""', cursor) else character
            end = _quoted(text, cursor, quote)
            tokens.append(Token("<literal>", line))
            line += text.count("\n", cursor, end)
            cursor = end
            continue
        token = _TOKEN.match(text, cursor)
        if token is None or character == "\\" or not character.isascii():
            raise Unlexable("unsupported source token")
        tokens.append(Token(token[0], line))
        cursor = token.end()
    return tokens


def _integer(tokens):
    if len(tokens) == 2 and tokens[0] == "-":
        digits, sign = tokens[1], -1
    elif len(tokens) == 1:
        digits, sign = tokens[0], 1
    else:
        return None
    return sign * int(digits) if _DECIMAL.fullmatch(digits) else None


def _length_operand(tokens):
    if (len(tokens) == 4 and tokens[0] == "len" and tokens[1] == "(" and tokens[3] == ")"
            and _IDENTIFIER.fullmatch(tokens[2]) and tokens[2] not in _RESERVED_OPERANDS):
        return f"len({tokens[2]})"
    if (len(tokens) == 5 and tokens[1:] == [".", "len", "(", ")"]
            and _IDENTIFIER.fullmatch(tokens[0]) and tokens[0] not in _RESERVED_OPERANDS):
        return f"{tokens[0]}.len()"
    if (len(tokens) == 3 and tokens[1:] == [".", "length"]
            and _IDENTIFIER.fullmatch(tokens[0]) and tokens[0] not in _RESERVED_OPERANDS):
        return f"{tokens[0]}.length"
    return None


def _comparison(tokens):
    if len(tokens) in {3, 4}:
        if _IDENTIFIER.fullmatch(tokens[0]) and tokens[1] in _RELATIONS:
            operand, operation, literal = tokens[0], tokens[1], _integer(tokens[2:])
            if operand not in _RESERVED_OPERANDS and literal is not None:
                return operand, operation, literal
        if _IDENTIFIER.fullmatch(tokens[-1]) and tokens[-2] in _RELATIONS:
            operand, operation, literal = tokens[-1], REVERSED[tokens[-2]], _integer(tokens[:-2])
            if operand not in _RESERVED_OPERANDS and literal is not None:
                return operand, operation, literal
    if 5 <= len(tokens) <= 8:
        for idx, tok in enumerate(tokens):
            if tok not in _RELATIONS:
                continue
            left_len = _length_operand(tokens[:idx])
            if left_len is not None:
                literal = _integer(tokens[idx + 1:])
                if literal is not None and literal >= 0:
                    return left_len, tok, literal
            right_len = _length_operand(tokens[idx + 1:])
            if right_len is not None:
                literal = _integer(tokens[:idx])
                if literal is not None and literal >= 0:
                    return right_len, REVERSED[tok], literal
    return None


def _matched_delimiters(tokens):
    stack = []
    pairs = {}
    openings = {"(", "[", "{"}
    closing = {")": "(", "]": "[", "}": "{"}
    for index, token in enumerate(tokens):
        value = token.text
        if value in openings:
            stack.append(index)
        elif value in closing:
            if not stack or tokens[stack[-1]].text != closing[value]:
                raise Unlexable("unbalanced delimiters")
            pairs[index] = stack.pop()
    if stack:
        raise Unlexable("unbalanced delimiters")
    return pairs


def _function_parameters(tokens, brace, pairs, language):
    close = brace - 1
    return_type = None
    arrow = language in _JS and close >= 0 and tokens[close].text == "=>"
    if arrow:
        close -= 1
    if (language == "TypeScript" and close >= 2 and tokens[close - 1].text == ":"
            and tokens[close].text in {"number", "boolean", "string", "void", "unknown", "never"}):
        return_type = tokens[close].text
        close -= 2
    if close < 0 or tokens[close].text != ")":
        return None
    start = pairs[close]
    if arrow:
        if start < 3 or tokens[start - 3].text != "const" or tokens[start - 1].text != "=":
            return None
        function = tokens[start - 2].text
        before = "const"
    else:
        if start < 2:
            return None
        function = tokens[start - 1].text
        before = tokens[start - 2].text
    if not _IDENTIFIER.fullmatch(function):
        return None
    if function in _RESERVED_OPERANDS | {"switch", "catch", "with", "synchronized"}:
        return None
    if language in _JS and not arrow and before != "function":
        return None
    if language in _JS and start >= 3 and tokens[start - 3].text == "async":
        return None
    if language == "C" and before not in _C_RETURN_TYPES:
        return None
    if language == "Java" and not _IDENTIFIER.fullmatch(before):
        return None
    if language in {"C", "Java"}:
        return_type = before

    declarations = [[]]
    for token in tokens[start + 1:close]:
        if token.text in {"(", ")", "{", "}", "..."}:
            return None
        if token.text in {"[", "]"} and language != "TypeScript":
            return None
        if token.text == ",":
            declarations.append([])
        else:
            declarations[-1].append(token.text)
    allowed = set()
    for parts in declarations:
        if language == "JavaScript" and len(parts) == 1:
            name = parts[0]
        elif language == "TypeScript" and len(parts) == 3 and parts[1:] == [":", "number"]:
            name = parts[0]
        elif (language == "TypeScript" and len(parts) == 3 and parts[1:] == [":", "string"]
              and _IDENTIFIER.fullmatch(parts[0]) and parts[0] not in _RESERVED_OPERANDS):
            allowed.add(f"{parts[0]}.length")
            continue
        elif (language == "TypeScript" and len(parts) == 5 and parts[1] == ":"
              and parts[2] in {"number", "string", "boolean"} and parts[3:] == ["[", "]"]
              and _IDENTIFIER.fullmatch(parts[0]) and parts[0] not in _RESERVED_OPERANDS):
            allowed.add(f"{parts[0]}.length")
            continue
        elif language == "Java" and len(parts) == 2 and parts[0] == "int":
            name = parts[1]
        elif language == "C" and parts[:-1] in (["int"], ["signed"], ["signed", "int"]):
            name = parts[-1]
        else:
            continue
        if (_IDENTIFIER.fullmatch(name) and name not in _RESERVED_OPERANDS
                and (language != "C" or "$" not in name)):
            allowed.add(name)
    return FunctionScope(function, brace, frozenset(allowed), return_type) if allowed else None


def _pure_return(tokens, index, scope, language):
    if index != scope.opening + 1:
        return None
    if language in _JS and tokens[index].line != tokens[index + 1].line:
        return None
    type_matches = (
        language == "JavaScript" or
        language == "TypeScript" and scope.return_type in {None, "boolean"} or
        language == "Java" and scope.return_type == "boolean" or
        language == "C" and scope.return_type == "int"
    )
    if not type_matches:
        return None
    for width in (3, 4, 5, 6):
        end = index + 1 + width
        if [token.text for token in tokens[end:end + 2]] == [";", "}"]:
            condition = _comparison([token.text for token in tokens[index + 1:end]])
            if condition:
                return condition, tokens[end].line
    return None


def _branch(tokens, index):
    if tokens[index + 1].text != "(":
        return None
    for end in (index + 5, index + 6, index + 7, index + 8):
        if end + 1 < len(tokens) and tokens[end].text == ")" and tokens[end + 1].text == "{":
            condition = _comparison([item.text for item in tokens[index + 2:end]])
            if condition:
                return condition, tokens[end].line
    return None


def _literal_return(tokens, start, language):
    if start >= len(tokens) or tokens[start].text != "return":
        return None
    for end in (start + 2, start + 3):
        if end >= len(tokens) or tokens[end].text != ";":
            continue
        if language in _JS and tokens[start].line != tokens[start + 1].line:
            return None
        expression = [token.text for token in tokens[start + 1:end]]
        value = _integer(expression)
        if len(expression) == 1 and expression[0] in {"true", "false"}:
            value = expression[0] == "true"
        if value is not None:
            return value, end + 1
    return None


def _literal_branch_function(tokens, index, language, scope, close, maximum):
    if index != scope.opening + 1 or tokens[index + 1].text != "(":
        return None
    condition = _comparison([token.text for token in tokens[index + 2:close]])
    if not condition:
        return None
    block = tokens[close + 1].text == "{"
    positive = _literal_return(tokens, close + 1 + block, language)
    if not positive:
        return None
    on_true, end = positive
    if block and (end >= len(tokens) or tokens[end].text != "}"):
        return None
    negative = _literal_return(tokens, end + block, language)
    if not negative or negative[1] >= len(tokens) or tokens[negative[1]].text != "}":
        return None
    on_false, end = negative
    if type(on_true) is not type(on_false) or on_true == on_false:
        return None
    required = {"Java": "int", "C": "int", "TypeScript": "number"}.get(language)
    if type(on_true) is bool:
        if language == "C":
            return None
        required = "boolean"
    if (scope.return_type and scope.return_type != required
            or max(abs(on_true), abs(on_false)) > maximum):
        return None
    return condition, tokens[end - 1].line, on_true, on_false


def _standard_number_calls(tokens):
    """Screen out visible rebinding before offering a conditional builtin witness."""
    words = [token.text for token in tokens]
    if "eval" in words or "with" in words:
        return False
    return all(
        words[index:index + 4] == ["Number", ".", "isSafeInteger", "("]
        and (index == 0 or words[index - 1] not in {".", "?."})
        for index, word in enumerate(words) if word == "Number"
    )


def _safe_integer_member(tokens):
    if len(tokens) not in {15, 16}:
        return None
    if tokens[:5] != ["!", "Number", ".", "isSafeInteger", "("] or tokens[8:10] != [")", "||"]:
        return None
    owner, dot, member = tokens[5:8]
    if (dot != "." or owner in _RESERVED_OPERANDS or not _IDENTIFIER.fullmatch(owner)
            or not _IDENTIFIER.fullmatch(member) or tokens[10:13] != [owner, ".", member]
            or tokens[13] not in _RELATIONS):
        return None
    boundary = _integer(tokens[14:])
    if boundary is None:
        return None
    return f"{owner}.{member}", tokens[13], boundary


def language_witnesses(source: Source) -> list[LanguageWitness]:
    """Return validated Tier 2 local guards from the supported languages."""
    language = _LANGUAGES.get(PurePosixPath(source.path).suffix.lower())
    if not language or len(source.text) > _MAX_SOURCE_BYTES:
        return []
    cache_key = ANALYSIS_CACHE.key("lang_witness", source.repo, source.path, language, source.text)
    return list(ANALYSIS_CACHE.get_or_compute(
        cache_key, lambda: _extract_language_witnesses(source, language),
    ))


def _go_rust_header(tokens, brace, pairs, language):
    """Parse a typed Go or Rust function header immediately preceding `{`."""
    ret_idx = brace - 1
    if ret_idx < 0:
        return None
    ret_type = tokens[ret_idx].text
    if language == "Go":
        if ret_type not in {"bool", "int", "int32", "int64"}:
            return None
        close = ret_idx - 1
    else:
        if ret_type not in {"bool", "i32", "i64"}:
            return None
        if ret_idx < 3 or [tokens[ret_idx - 2].text, tokens[ret_idx - 1].text] != ["-", ">"]:
            return None
        close = ret_idx - 3
    if close < 0 or tokens[close].text != ")":
        return None
    open_p = pairs[close]
    if open_p < 2:
        return None
    fn_name = tokens[open_p - 1].text
    kw = tokens[open_p - 2].text
    expected_kw = "func" if language == "Go" else "fn"
    if kw != expected_kw or not _IDENTIFIER.fullmatch(fn_name) or fn_name in _RESERVED_OPERANDS:
        return None

    declarations = [[]]
    for token in tokens[open_p + 1:close]:
        if token.text in {"(", ")", "{", "}", "..."}:
            return None
        if token.text == ",":
            declarations.append([])
        else:
            declarations[-1].append(token.text)
    allowed = set()
    if language == "Go":
        # Handle Go grouped params (`a, b int`), scalars (`count int`), strings, and slices (`items []int`).
        pending_names = []
        for parts in declarations:
            if len(parts) == 1 and _IDENTIFIER.fullmatch(parts[0]):
                pending_names.append(parts[0])
            elif len(parts) == 2 and _IDENTIFIER.fullmatch(parts[0]):
                if parts[1] in {"int", "int32", "int64"}:
                    allowed.update(n for n in (*pending_names, parts[0]) if n not in _RESERVED_OPERANDS)
                elif parts[1] == "string":
                    allowed.update(f"len({n})" for n in (*pending_names, parts[0]) if n not in _RESERVED_OPERANDS)
                pending_names.clear()
            elif (len(parts) == 4 and _IDENTIFIER.fullmatch(parts[0])
                  and parts[1:3] == ["[", "]"] and parts[3] in {"int", "int32", "int64", "string", "byte"}):
                allowed.update(f"len({n})" for n in (*pending_names, parts[0]) if n not in _RESERVED_OPERANDS)
                pending_names.clear()
            else:
                pending_names.clear()
    else:
        for parts in declarations:
            if (len(parts) == 3 and _IDENTIFIER.fullmatch(parts[0])
                    and parts[1] == ":" and parts[2] in {"i32", "i64"}
                    and parts[0] not in _RESERVED_OPERANDS):
                allowed.add(parts[0])
            elif (len(parts) == 4 and _IDENTIFIER.fullmatch(parts[0])
                  and parts[1:] == [":", "&", "str"] and parts[0] not in _RESERVED_OPERANDS):
                allowed.add(f"{parts[0]}.len()")
            elif (len(parts) == 6 and _IDENTIFIER.fullmatch(parts[0])
                  and parts[1:4] == [":", "&", "["] and parts[5] == "]"
                  and parts[4] in {"i32", "i64", "u8", "usize"}
                  and parts[0] not in _RESERVED_OPERANDS):
                allowed.add(f"{parts[0]}.len()")
    if not allowed:
        return None
    return FunctionScope(fn_name, brace, frozenset(allowed), ret_type), tokens[open_p - 2].line


def _parse_go_rust_literal(expr: list[str], ret_type: str):
    if len(expr) == 1 and expr[0] in {"true", "false"}:
        return (expr[0] == "true") if ret_type == "bool" else None
    val = _integer(expr)
    return val if val is not None and ret_type != "bool" else None


def _parse_go_rust_branch_body(body: list[str], ret_type: str, language: str):
    """Parse `if <cond> { [return] <lit> [;] } [else {] [return] <lit> [;] [}]`."""
    if not body or body[0] != "if":
        return None
    try:
        lbrace = body.index("{", 1)
    except ValueError:
        return None
    cond_tokens = body[1:lbrace]
    if len(cond_tokens) >= 2 and cond_tokens[0] == "(" and cond_tokens[-1] == ")":
        cond_tokens = cond_tokens[1:-1]
    cond = _comparison(cond_tokens)
    if not cond:
        return None
    try:
        rbrace = body.index("}", lbrace + 1)
    except ValueError:
        return None

    def _extract_ret(seg: list[str]):
        if seg and seg[-1] == ";":
            seg = seg[:-1]
        if seg and seg[0] == "return":
            seg = seg[1:]
        elif language == "Go":
            return None
        return _parse_go_rust_literal(seg, ret_type)

    on_true = _extract_ret(body[lbrace + 1:rbrace])
    if on_true is None:
        return None
    rest = body[rbrace + 1:]
    if rest and rest[0] == "else":
        if len(rest) < 3 or rest[1] != "{" or rest[-1] != "}":
            return None
        rest = rest[2:-1]
    on_false = _extract_ret(rest)
    if on_false is None or type(on_true) is not type(on_false) or on_true == on_false:
        return None
    return cond, on_true, on_false


def _go_rust_witnesses(source: Source, language: str) -> list[LanguageWitness]:
    """Validate small typed Go and Rust integer boundary functions using a token lexer."""
    text = source.text.replace("\r\n", "\n")
    try:
        if len(text.encode("utf-8")) > _MAX_SOURCE_BYTES:
            return []
        tokens = _lex(text, language)
        pairs = _matched_delimiters(tokens)
    except (Unlexable, UnicodeError):
        return []
    if language == "Go" and '"unsafe"' in text:
        return []
    # Strict safety abstention on unsafe code, Rust macros, or Go builtin `len` shadowing.
    go_shadows_len = False
    for idx, tok in enumerate(tokens):
        if tok.text == "unsafe":
            return []
        if language == "Rust" and tok.text == "!" and idx > 0 and _IDENTIFIER.fullmatch(tokens[idx - 1].text):
            return []
        if language == "Go" and tok.text == "len":
            prev_t = tokens[idx - 1].text if idx > 0 else ""
            next_t = tokens[idx + 1].text if idx + 1 < len(tokens) else ""
            if prev_t in {"func", "var"} or next_t in {":=", "=", "int", "int32", "int64", "string"}:
                go_shadows_len = True

    closes = {opening: close for close, opening in pairs.items()}
    domain = "a signed 32-bit int" if language == "Go" else "a signed 32-bit i32"
    maximum = 2**31 - 1
    found = []
    for idx, tok in enumerate(tokens):
        if tok.text != "{":
            continue
        parsed = _go_rust_header(tokens, idx, pairs, language)
        if not parsed:
            continue
        scope, start_line = parsed
        end_brace = closes.get(idx)
        if end_brace is None:
            continue
        end_line = tokens[end_brace].line
        body = [t.text for t in tokens[idx + 1:end_brace]]
        if not body:
            continue

        # Case 1: pure boolean comparison return (`return x <= 10` / `10 >= x`)
        if scope.return_type == "bool":
            pure = body[:-1] if body[-1] == ";" else body
            if pure and pure[0] == "return":
                pure = pure[1:]
            elif language == "Go":
                pure = []
            cond = _comparison(pure)
            if (cond and cond[0] in scope.parameters and abs(cond[2]) <= maximum
                    and not (go_shadows_len and cond[0].startswith("len("))):
                param, comp, bound = cond
                expected = comp in {"<=", ">="}
                found.append(LanguageWitness(
                    source, scope.name, param, start_line, end_line, bound,
                    comp, expected, not expected, False, language, domain,
                ))
                if len(found) == _MAX_WITNESSES:
                    break
                continue

        # Case 2: guarded literal return (`if x <= 10 { return 1 } return 0` or Rust `if x <= 10 { 1 } else { 0 }`)
        branch = _parse_go_rust_branch_body(body, scope.return_type, language)
        if branch:
            (param, comp, bound), on_true, on_false = branch
            if (param in scope.parameters and abs(bound) <= maximum
                    and not (go_shadows_len and param.startswith("len("))):
                expected, alternative = (on_true, on_false) if comp in {"<=", ">="} else (on_false, on_true)
                found.append(LanguageWitness(
                    source, scope.name, param, start_line, end_line, bound,
                    comp, expected, alternative, False, language, domain,
                ))
                if len(found) == _MAX_WITNESSES:
                    break
    return found


def _extract_language_witnesses(source: Source, language: str) -> list[LanguageWitness]:
    if language in {"Go", "Rust"}:
        return _go_rust_witnesses(source, language)
    text = source.text.replace("\r\n", "\n")
    try:
        if len(text.encode("utf-8")) > _MAX_SOURCE_BYTES:
            return []
        tokens = _lex(text, language)
        pairs = _matched_delimiters(tokens)
    except (Unlexable, UnicodeError):
        return []
    domain = ("a primitive safe-integer Number" if language in _JS
              else "a signed 32-bit int")
    maximum = (2**53 - 1) if language in _JS else (2**31 - 1)
    allow_member_guards = language in _JS and _standard_number_calls(tokens)
    found, scopes = [], []
    closes = {opening: close for close, opening in pairs.items()}
    guards_by_line = Counter(token.line for token in tokens if token.text == "if")
    for index, token in enumerate(tokens):
        if token.text == "{":
            scopes.append(_function_parameters(tokens, index, pairs, language))
        elif token.text == "}":
            scopes.pop()
        if (allow_member_guards and token.text == "if" and guards_by_line[token.line] == 1
                and index > 0 and tokens[index - 1].text not in {".", "?.", "#", ")"}
                and index + 1 < len(tokens) and tokens[index + 1].text == "("):
            for end in (index + 17, index + 18):
                if (end + 1 >= len(tokens)
                        or tokens[end].text != ")" or pairs.get(end) != index + 1
                        or tokens[end + 1].text != "{"):
                    continue
                guard = _safe_integer_member([item.text for item in tokens[index + 2:end]])
                if guard and abs(guard[2]) <= maximum:
                    member, comparison, boundary = guard
                    expected = comparison in {"<=", ">="}
                    found.append(SafeIntegerMemberWitness(
                        source, "", member, token.line, tokens[end].line, boundary,
                        comparison, expected, not expected, True, language, domain,
                    ))
                    break
            if len(found) == _MAX_WITNESSES:
                break
        if index + 5 >= len(tokens) or not scopes or not scopes[-1]:
            continue
        scope = scopes[-1]
        branch_only = token.text == "if"
        found_condition = None
        if branch_only and guards_by_line[token.line] == 1 and tokens[index - 1].text not in {".", "?.", "#", ")"}:
            close = closes.get(index + 1)
            literal = (_literal_branch_function(tokens, index, language, scope, close, maximum)
                       if close is not None and close + 1 < len(tokens) else None)
            if literal:
                (parameter, comparison, boundary), last_line, on_true, on_false = literal
                if parameter in scope.parameters and abs(boundary) <= maximum:
                    expected, alternative = ((on_true, on_false) if comparison in {"<=", ">="}
                                             else (on_false, on_true))
                    found.append(LanguageWitness(
                        source, scope.name, parameter, token.line, last_line, boundary,
                        comparison, expected, alternative, False, language, domain,
                    ))
                    if len(found) == _MAX_WITNESSES:
                        break
                    continue
            found_condition = _branch(tokens, index)
        elif token.text == "return":
            found_condition = _pure_return(tokens, index, scope, language)
        if found_condition is None:
            continue
        (parameter, comparison, boundary), last_line = found_condition
        if parameter not in scope.parameters or abs(boundary) > maximum:
            continue
        # At equality, the primitive numeric ordering operation holds precisely for inclusive guards.
        expected = comparison in {"<=", ">="}
        alternative = not expected
        if language == "C" and not branch_only:
            expected, alternative = int(expected), int(alternative)
        found.append(LanguageWitness(
            source, scope.name, parameter, token.line, last_line, boundary,
            comparison, expected, alternative, branch_only, language, domain,
        ))
        if len(found) == _MAX_WITNESSES:
            break
    return found

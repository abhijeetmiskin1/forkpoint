"""Zero-execution static ReDoS (catastrophic backtracking) regex detector (pure Python 3.11 stdlib)."""

import ast
import re


# Linear-time structural regex heuristics (no nested quantifiers in our own patterns!)
# 1. Nested quantifier on a capturing/non-capturing group: e.g., (a+)+, (\w+)*, (.+){2,}
_NESTED_QUANTIFIER_RE = re.compile(
    r"\((?:\?:)?[^()]{1,80}[+*][^()]{0,40}\)\s*(?:[+*]|\{\d+,\d*\})"
)
# 2. Overlapping alternation inside a quantified group: e.g., (a|a)+, (\w|\w)+, (.|.)*
_OVERLAPPING_ALT_RE = re.compile(
    r"\((?:\?:)?([A-Za-z0-9_\\.]+)\|\1\)\s*(?:[+*]|\{\d+,\d*\})"
)
# 3. Adjacent unbounded wildcards: e.g., .*.* or .+.+
_ADJACENT_WILDCARD_RE = re.compile(r"(?:\.\*|\.\+)(?:\.\*|\.\+)")

_PYTHON_RE_FUNCS = frozenset({"compile", "match", "search", "fullmatch", "findall", "finditer", "sub", "subn", "split"})

# Polyglot backtracking regex extraction (JS/TS new RegExp uses a backtracking engine;
# Go regexp and Rust regex use linear-time NFA/RE2 engines immune to catastrophic backtracking).
_POLYGLOT_REGEX_CALL_RE = re.compile(
    r"""(?:new\s+RegExp)\s*\(\s*["'`]([^"'`\n]{3,160})["'`]"""
)


def _strip_escaped_and_char_classes(pattern: str) -> str:
    """Replace escaped chars and [...] character classes so literal +/* do not cause false positives."""
    out: list[str] = []
    i = 0
    n = len(pattern)
    in_class = False
    while i < n:
        ch = pattern[i]
        if ch == "\\" and i + 1 < n:
            out.append("x")
            i += 2
            continue
        if ch == "[" and not in_class:
            in_class = True
            out.append("c")
            i += 1
            continue
        if ch == "]" and in_class:
            in_class = False
            i += 1
            continue
        if in_class:
            i += 1
            continue
        out.append(ch)
        i += 1
    return "".join(out)


def _classify_pattern(pattern: str) -> tuple[str, str] | None:
    """Inspect a regex pattern string statically (never compiles or runs it)."""
    if not isinstance(pattern, str) or len(pattern) < 4 or len(pattern) > 512:
        return None
    normalized = _strip_escaped_and_char_classes(pattern)
    if _NESTED_QUANTIFIER_RE.search(normalized):
        return (
            "nested_quantifier",
            "Nested quantifier inside quantified group can cause exponential backtracking (ReDoS).",
        )
    if _OVERLAPPING_ALT_RE.search(normalized):
        return (
            "overlapping_alternation",
            "Duplicate/overlapping alternation inside quantified group can cause exponential backtracking (ReDoS).",
        )
    if _ADJACENT_WILDCARD_RE.search(normalized):
        return (
            "adjacent_unbounded_wildcards",
            "Adjacent unbounded wildcards (.*.* / .+.+) can cause polynomial backtracking (ReDoS).",
        )
    return None


def _scan_python_redos(source, max_findings: int) -> list[dict]:
    findings: list[dict] = []
    try:
        tree = ast.parse(source.text)
    except (SyntaxError, ValueError, RecursionError):
        return findings

    fn_stack: list[str] = []

    class _Visitor(ast.NodeVisitor):
        def visit_FunctionDef(self, node: ast.FunctionDef):
            fn_stack.append(node.name)
            self.generic_visit(node)
            fn_stack.pop()

        def visit_AsyncFunctionDef(self, node: ast.AsyncFunctionDef):
            fn_stack.append(node.name)
            self.generic_visit(node)
            fn_stack.pop()

        def visit_Call(self, node: ast.Call):
            if len(findings) >= max_findings:
                return
            func_name = ""
            if isinstance(node.func, ast.Attribute) and isinstance(node.func.value, ast.Name):
                if node.func.value.id in {"re", "regex"} and node.func.attr in _PYTHON_RE_FUNCS:
                    func_name = f"{node.func.value.id}.{node.func.attr}"
            if func_name and node.args:
                arg0 = node.args[0]
                if isinstance(arg0, ast.Constant) and isinstance(arg0.value, str):
                    hit = _classify_pattern(arg0.value)
                    if hit:
                        kind, reason = hit
                        lineno = int(getattr(node, "lineno", 1) or 1)
                        findings.append({
                            "path": source.path,
                            "language": "Python",
                            "line": lineno,
                            "function": fn_stack[-1] if fn_stack else "",
                            "call": func_name,
                            "kind": kind,
                            "pattern": arg0.value[:120],
                            "reason": reason,
                            "evidence": [source.evidence(lineno, lineno)],
                        })
            self.generic_visit(node)

    _Visitor().visit(tree)
    return findings


def _scan_polyglot_redos(source, max_findings: int) -> list[dict]:
    findings: list[dict] = []
    ext = source.path.rsplit(".", 1)[-1].lower() if "." in source.path else ""
    lang_map = {"go": "Go", "rs": "Rust", "js": "JavaScript", "mjs": "JavaScript", "ts": "TypeScript", "tsx": "TypeScript"}
    lang = lang_map.get(ext)
    if not lang:
        return findings
    for lineno, line in enumerate(source.text.splitlines(), start=1):
        if len(findings) >= max_findings:
            break
        for m in _POLYGLOT_REGEX_CALL_RE.finditer(line):
            pat = m.group(1)
            hit = _classify_pattern(pat)
            if hit:
                kind, reason = hit
                findings.append({
                    "path": source.path,
                    "language": lang,
                    "line": lineno,
                    "function": "",
                    "call": m.group(0).split("(")[0].strip(),
                    "kind": kind,
                    "pattern": pat[:120],
                    "reason": reason,
                    "evidence": [source.evidence(lineno, lineno)],
                })
                break
    return findings


def scan_redos_patterns(source, *, max_findings: int = 16) -> list[dict]:
    """Statically scan committed source for ReDoS-vulnerable regex patterns without executing them."""
    if source.path.endswith(".py"):
        return _scan_python_redos(source, max_findings)
    return _scan_polyglot_redos(source, max_findings)

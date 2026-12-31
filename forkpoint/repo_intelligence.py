"""Summarize committed syntax without executing or trusting project descriptions."""

import ast
from dataclasses import dataclass
from pathlib import PurePosixPath
import re

from .cache import ANALYSIS_CACHE, parsed_ast
from .repository import CONFIG_NAMES, LANGUAGES, READMES, Snapshot, Source


@dataclass(frozen=True)
class Symbol:
    kind: str
    name: str
    source: Source
    start_line: int
    end_line: int

    @property
    def evidence(self):
        return self.source.evidence(self.start_line, self.end_line)


@dataclass(frozen=True)
class RepositoryIntelligence:
    symbols: tuple[Symbol, ...] = ()
    languages: tuple[Symbol, ...] = ()
    signals: tuple[tuple[str, Symbol], ...] = ()
    documentation: tuple[Symbol, ...] = ()


_LANGUAGE_PATTERNS = {
    "Python": r"\bpython\b",
    "JavaScript": r"\b(?:javascript|node(?:\.js)?)\b",
    "TypeScript": r"\btypescript\b",
    "Java": r"\bjava\b",
    "C": r"\bC\b(?![+#])",
    "C++": r"(?<!\w)C\+\+(?:\d+)?(?!\w)",
    "SQL": r"\bsql(?:ite)?\b",
}
REQUIREMENT_SIGNALS = {
    **_LANGUAGE_PATTERNS,
    "automated tests": r"\b(?:test(?:s|ing)?|unittest|pytest)\b",
    "HTTP APIs": r"\b(?:https?|rest|apis?)\b",
    "storage": r"\b(?:stor(?:age|ing|e)|database|persist(?:ence|ent)?)\b",
    "command-line interface": r"\b(?:cli|command[- ]line)\b",
    "concurrency": r"\b(?:concurren\w*|threads?|async\w*)\b",
}
_JS = frozenset({".js", ".cjs", ".mjs", ".jsx", ".ts", ".tsx"})
_C = frozenset({".c", ".h", ".cc", ".cpp", ".hpp"})
_IDENTIFIER = r"[A-Za-z_$][A-Za-z0-9_$]*"
_CLASS = re.compile(r"^\s*(?:(?:export|default|public|private|protected|final|abstract|static)\s+)*"
                    rf"(class|interface|struct|enum|record)\s+({_IDENTIFIER})\b")
_JS_FUNCTION = re.compile(r"^\s*(?:(?:export|default|async)\s+)*"
                          rf"function\s*\*?\s+({_IDENTIFIER})\s*\(")
_JS_BOUND_FUNCTION = re.compile(r"^\s*(?:export\s+)?(?:const|let)\s+"
                                rf"({_IDENTIFIER})\b[^=;]*=\s*(?:async\s+)?"
                                rf"(?:function\b|(?:{_IDENTIFIER}|\([^)]*\))\s*=>)")
_C_FUNCTION = re.compile(rf"^\s*(?:{_IDENTIFIER}[\s*&<>\[\],]+)+({_IDENTIFIER})\s*\([^;]*\)"
                         r"\s*(?:throws\s+[\w., ]+)?\s*\{")
_NO_FUNCTION = {"if", "else", "for", "while", "switch", "catch", "return", "new"}
_NONCODE = re.compile(
    r'//[^\n]*|/\*[\s\S]*?(?:\*/|\Z)|"""[\s\S]*?(?:"""|\Z)'
    r'|"(?:\\[\s\S]|[^"\\])*"|\'(?:\\[\s\S]|[^\'\\])*\'|`(?:\\[\s\S]|[^`\\])*`'
)
_CODE_SIGNALS = {
    "HTTP APIs": r"\b(?:HttpServer|https?\.createServer|\.createServer|\.listenAndServe)\s*\(",
    "SQL": r"\b(?:DriverManager\.getConnection|[\w.]+\.prepareStatement|sqlite3_open(?:_v2)?)\s*\(",
    "storage": r"\b(?:fs\.(?:writeFile|createWriteStream)|Files\.(?:write|newOutputStream)|"
               r"fwrite|sqlite3_open(?:_v2)?)\s*\(",
    "concurrency": r"\b(?:new\s+Thread|pthread_create|std::thread)\s*\(",
}
_PYTHON_VERBS = {
    "HTTP APIs": ("http.server.HTTPServer", "http.server.ThreadingHTTPServer", "uvicorn.run"),
    "SQL": ("sqlite3.connect", "psycopg.connect"),
    "storage": ("sqlite3.connect", "psycopg.connect", "json.dump", "os.replace", "pathlib.Path.write_text"),
    "command-line interface": ("argparse.ArgumentParser",),
    "concurrency": ("threading.Thread", "asyncio.create_task", "concurrent.futures.ThreadPoolExecutor"),
}
_PYTHON_VERB_MAP = {verb: label for label, verbs in _PYTHON_VERBS.items() for verb in verbs}
_CONFIG_KEYS = {
    "package.json": r'"(scripts|dependencies|devDependencies|main|bin|exports)"\s*:',
    "pyproject.toml": r'\s*(\[(?:project(?:\.scripts)?|build-system)\]|(?:dependencies|requires-python)\s*=)',
    "requirements.txt": r'\s*([A-Za-z][A-Za-z0-9_.-]*)(?:\[|[~=<>;]|\s*$)',
    "dockerfile": r'\s*(FROM|ENTRYPOINT|CMD|USER|WORKDIR)\b',
    "makefile": r'\s*([a-zA-Z0-9][a-zA-Z0-9_-]*)\s*:[^=]',
    "cmakelists.txt": r'\s*(add_executable|add_library|target_link_libraries)\s*\(',
    "pom.xml": r'\s*<(dependencies|dependency|artifactId)>',
    "build.gradle": r'\s*(dependencies|plugins)\s*\{',
    "build.gradle.kts": r'\s*(dependencies|plugins)\s*\{',
    "cargo.toml": r'\s*\[(package|dependencies|dev-dependencies)\]',
    "go.mod": r'\s*(module|require|go)\b',
    "tsconfig.json": r'\s*"(compilerOptions|include|files)"\s*:',
}


def _path(node):
    attributes = []
    while isinstance(node, ast.Attribute):
        attributes.append(node.attr)
        node = node.value
    if not isinstance(node, ast.Name):
        return ""
    return ".".join([node.id, *reversed(attributes)])


def _symbol(source, kind, name, start, end=None):
    return Symbol(kind, name, source, start, end or start)


def _has_assertion(node):
    return any(isinstance(part, ast.Assert)
               or (isinstance(part, ast.Call) and isinstance(part.func, ast.Attribute)
                   and part.func.attr.startswith("assert"))
               for part in ast.walk(node))


_SKIP_TYPES = frozenset({
    ast.Load, ast.Store, ast.Del, ast.arg, ast.Name, ast.Constant,
    ast.Add, ast.Sub, ast.Mult, ast.Div, ast.Mod, ast.Eq, ast.NotEq,
    ast.Lt, ast.LtE, ast.Gt, ast.GtE, ast.And, ast.Or, ast.Not,
})
_GO = frozenset({".go"})
_RS = frozenset({".rs"})
_GO_FUNC = re.compile(rf"^\s*func\s+(?:\([^)]*\)\s*)?({_IDENTIFIER})\s*\(")
_GO_TYPE = re.compile(rf"^\s*type\s+({_IDENTIFIER})\s+(struct|interface)\b")
_RS_FUNC = re.compile(rf"^\s*(?:pub(?:\([^)]*\))?\s+)?(?:async\s+)?fn\s+({_IDENTIFIER})\s*(?:<[^>]*>)?\s*\(")
_RS_TYPE = re.compile(rf"^\s*(?:pub(?:\([^)]*\))?\s+)?(struct|enum|trait)\s+({_IDENTIFIER})\b")
_GO_RS_SIGNALS = {
    "HTTP APIs": r"\b(?:http\.ListenAndServe|http\.HandleFunc|axum::Router|actix_web::HttpServer)\b",
    "SQL": r"\b(?:sql\.Open|sqlx::query|rusqlite::Connection)\b",
    "storage": r"\b(?:os\.WriteFile|std::fs::write|sql\.Open)\b",
    "concurrency": r"\b(?:go\s+func|tokio::spawn|std::thread::spawn)\b",
}


def _python(source):
    try:
        tree = parsed_ast(source.text)
    except (SyntaxError, ValueError, RecursionError):
        return [], {}
    symbols = []
    signals = {}
    aliases = {}
    for node in tree.body:
        if type(node) is ast.Import:
            for imported in node.names:
                root = imported.name.split(".", 1)[0]
                aliases[imported.asname or root] = imported.name if imported.asname else root
                symbols.append(_symbol(source, "import", imported.name, node.lineno))
        elif type(node) is ast.ImportFrom:
            module = "." * node.level + (node.module or "")
            for imported in node.names:
                qualified = f"{module}.{imported.name}" if node.module else f"{module}{imported.name}"
                if not node.level:
                    aliases[imported.asname or imported.name] = qualified
                symbols.append(_symbol(source, "import", qualified, node.lineno))
    is_test_file = any(part.lower().startswith("test") for part in PurePosixPath(source.path).parts)
    skip = _SKIP_TYPES
    stack = [tree]
    pop = stack.pop
    append = stack.append
    while stack:
        node = pop()
        cls = type(node)
        if cls is ast.FunctionDef or cls is ast.AsyncFunctionDef:
            kind = "test" if is_test_file and node.name.startswith("test") else "function"
            if node.name == "main":
                kind = "entry-point declaration"
            symbols.append(_symbol(source, kind, node.name, node.lineno))
            if kind == "test" and _has_assertion(node):
                signals.setdefault("automated tests", symbols[-1])
        elif cls is ast.ClassDef:
            symbols.append(_symbol(source, "class", node.name, node.lineno))
        elif cls is ast.If or cls is ast.While:
            symbols.append(_symbol(source, "guard", cls.__name__.lower(),
                                   node.lineno, node.test.end_lineno))
        elif cls is ast.Raise:
            symbols.append(_symbol(source, "error path", "raise", node.lineno, node.end_lineno))
        elif cls is ast.Assign or cls is ast.AnnAssign:
            targets = node.targets if cls is ast.Assign else (node.target,)
            for target in targets:
                t_cls = type(target)
                if t_cls is ast.Name and target.id.isupper() and type(node.value) is ast.Constant:
                    symbols.append(_symbol(source, "constant", target.id, node.lineno, node.end_lineno))
                elif t_cls is ast.Attribute and type(target.value) is ast.Name and target.value.id == "self":
                    symbols.append(_symbol(source, "state field", target.attr, node.lineno))
        elif cls is ast.Call:
            function = _path(node.func)
            root, separator, rest = function.partition(".")
            qualified = aliases.get(root, root) + separator + rest
            label = _PYTHON_VERB_MAP.get(qualified)
            if label is not None:
                signals.setdefault(label, _symbol(source, "call", qualified, node.lineno))
        for val in node.__dict__.values():
            v_cls = type(val)
            if v_cls is list:
                for item in val:
                    if isinstance(item, ast.AST) and type(item) not in skip:
                        append(item)
            elif isinstance(val, ast.AST) and v_cls not in skip:
                append(val)
    return symbols, signals


def _non_python(source, suffix):
    def mask(match):
        return "".join("\n" if character == "\n" else " " for character in match[0])

    raw_lines = source.text.split("\n")
    lines = _NONCODE.sub(mask, source.text).split("\n")
    symbols = []
    signals = {}
    is_test_file = any(part.lower().startswith("test") for part in PurePosixPath(source.path).parts) or source.path.endswith("_test.go")
    is_go = suffix in _GO
    is_rs = suffix in _RS
    for number, line in enumerate(lines, 1):
        if is_go:
            if match := _GO_TYPE.match(line):
                symbols.append(_symbol(source, match[2], match[1], number))
            if match := _GO_FUNC.match(line):
                name = match[1]
                kind = "entry-point declaration" if name == "main" else ("test" if is_test_file and name.startswith("Test") else "function")
                symbols.append(_symbol(source, kind, name, number))
                if kind == "test":
                    signals.setdefault("automated tests", symbols[-1])
            if re.match(r"\s*(?:if|for|switch)\b", line):
                symbols.append(_symbol(source, "guard", line.strip().split()[0], number))
            if re.search(r"\bpanic\s*\(", line):
                symbols.append(_symbol(source, "error path", "panic", number))
            if re.match(r"\s*import\b", line):
                imported = re.search(r'"([\w./@-]+)"', raw_lines[number - 1])
                if imported:
                    symbols.append(_symbol(source, "import", imported[1], number))
            for label, pattern in _GO_RS_SIGNALS.items():
                if re.search(pattern, line) and label not in signals:
                    signals[label] = _symbol(source, "call", label, number)
            continue
        if is_rs:
            if match := _RS_TYPE.match(line):
                symbols.append(_symbol(source, match[1], match[2], number))
            if match := _RS_FUNC.match(line):
                name = match[1]
                kind = "entry-point declaration" if name == "main" else "function"
                symbols.append(_symbol(source, kind, name, number))
            if re.search(r"#\[(?:tokio::)?test\]", line):
                test = _symbol(source, "test", "#[test]", number)
                symbols.append(test)
                signals.setdefault("automated tests", test)
            if re.match(r"\s*(?:if|while|match|for)\b", line):
                symbols.append(_symbol(source, "guard", line.strip().split()[0], number))
            if re.search(r"\b(?:panic!|unwrap_err)\s*\(", line):
                symbols.append(_symbol(source, "error path", "panic", number))
            if match := re.match(r"\s*use\s+([\w:]+)", line):
                symbols.append(_symbol(source, "import", match[1], number))
            for label, pattern in _GO_RS_SIGNALS.items():
                if re.search(pattern, line) and label not in signals:
                    signals[label] = _symbol(source, "call", label, number)
            continue
        if match := _CLASS.match(line):
            symbols.append(_symbol(source, match[1], match[2], number))
        function = ((_JS_FUNCTION.match(line) or _JS_BOUND_FUNCTION.match(line)) if suffix in _JS
                    else _C_FUNCTION.match(line))
        if function and function[1] not in _NO_FUNCTION:
            kind = "entry-point declaration" if function[1] == "main" else "function"
            symbols.append(_symbol(source, kind, function[1], number))
        if suffix in _JS and is_test_file and re.match(r"\s*(?:test|it)\s*\(", line):
            test = _symbol(source, "test", "test case", number)
            symbols.append(test)
            signals.setdefault("automated tests", test)
        if suffix == ".java" and is_test_file and re.search(r"@Test\b", line):
            test = _symbol(source, "test", "@Test", number)
            symbols.append(test)
            signals.setdefault("automated tests", test)
        if re.match(r"\s*(?:import|#\s*include)\b", line):
            imported = re.search(r'\b(?:from|include|import)\s*(?:["\'<])?([\w./@-]+)', raw_lines[number - 1])
            if imported:
                symbols.append(_symbol(source, "import", imported[1], number))
        if re.match(r"\s*(?:if|while|switch)\s*\(", line):
            symbols.append(_symbol(source, "guard", line.strip().split("(")[0].strip(), number))
        if re.match(r"\s*(?:throw|catch)\b", line):
            symbols.append(_symbol(source, "error path", "exception", number))
        if match := re.match(r"\s*#\s*define\s+([A-Z][A-Z0-9_]*)\s+[-+]?\d+", line):
            symbols.append(_symbol(source, "constant", match[1], number))
        for label, pattern in _CODE_SIGNALS.items():
            if re.search(pattern, line) and label not in signals:
                signals[label] = _symbol(source, "call", label, number)
    return symbols, signals


def _configuration(source, name):
    pattern = _CONFIG_KEYS[name]
    result = []
    for number, line in enumerate(source.text.split("\n"), 1):
        if match := re.search(pattern, line, re.I if name == "dockerfile" else 0):
            result.append(_symbol(source, "configuration", match[1], number))
    return result


def _first_line(source):
    return next((number for number, line in enumerate(source.text.split("\n"), 1) if line.strip()), None)


def inspect_repository(snapshot: Snapshot) -> RepositoryIntelligence:
    symbols = []
    languages = {}
    signals = {}
    documentation = []
    for source in snapshot.sources:
        file = PurePosixPath(source.path)
        name = file.name.lower()
        suffix = file.suffix.lower()
        first = _first_line(source)
        if first is None:
            continue
        if name in READMES:
            documentation.append(_symbol(source, "documentation", file.name, first))
            continue
        if name in CONFIG_NAMES:
            symbols.extend(_configuration(source, name))
            continue
        if suffix not in LANGUAGES:
            continue
        if suffix == ".py":
            cache_key = ANALYSIS_CACHE.key("repo_intel_py", source.repo, source.path, "", source.text)
            found, source_signals = ANALYSIS_CACHE.get_or_compute(
                cache_key, lambda: _python(source),
            )
        elif suffix in _JS or suffix in _C or suffix == ".java" or suffix in _GO or suffix in _RS:
            cache_key = ANALYSIS_CACHE.key("repo_intel_nonpy", source.repo, source.path, "", source.text, suffix)
            found, source_signals = ANALYSIS_CACHE.get_or_compute(
                cache_key, lambda: _non_python(source, suffix),
            )
        else:
            found, source_signals = [], {}
        symbols.extend(found)
        language = LANGUAGES[suffix]
        if language not in languages:
            line = min((symbol.start_line for symbol in found), default=first)
            languages[language] = _symbol(source, "language", language, line)
        for label, symbol in source_signals.items():
            signals.setdefault(label, symbol)
    order = lambda symbol: (symbol.source.path, symbol.start_line, symbol.kind, symbol.name)
    return RepositoryIntelligence(tuple(sorted(symbols, key=order)), tuple(languages.values()),
                                  tuple(signals.items()), tuple(documentation))

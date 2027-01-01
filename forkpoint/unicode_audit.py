"""Zero-execution Trojan Source (CVE-2021-42574 / CVE-2021-42694) and invisible Unicode detector."""

import re
import unicodedata


BIDI_CONTROLS = frozenset({
    "\u061c",  # ARABIC LETTER MARK
    "\u200e",  # LEFT-TO-RIGHT MARK
    "\u200f",  # RIGHT-TO-LEFT MARK
    "\u202a",  # LEFT-TO-RIGHT EMBEDDING
    "\u202b",  # RIGHT-TO-LEFT EMBEDDING
    "\u202c",  # POP DIRECTIONAL FORMATTING
    "\u202d",  # LEFT-TO-RIGHT OVERRIDE
    "\u202e",  # RIGHT-TO-LEFT OVERRIDE
    "\u2066",  # LEFT-TO-RIGHT ISOLATE
    "\u2067",  # RIGHT-TO-LEFT ISOLATE
    "\u2068",  # FIRST STRONG ISOLATE
    "\u2069",  # POP DIRECTIONAL ISOLATE
})

ZERO_WIDTH_CHARS = frozenset({
    "\u200b",  # ZERO WIDTH SPACE
    "\u200c",  # ZERO WIDTH NON-JOINER
    "\u200d",  # ZERO WIDTH JOINER
    "\u2060",  # WORD JOINER
    "\ufeff",  # ZERO WIDTH NO-BREAK SPACE / BOM
})

_IDENT_RE = re.compile(r"\b[^\W\d_][\w]*\b", re.UNICODE)


def escape_invisible(text: str) -> str:
    """Render invisible, bidi, or non-ASCII characters as explicit \\uXXXX escapes."""
    out = []
    for ch in text:
        code = ord(ch)
        if ch in BIDI_CONTROLS or ch in ZERO_WIDTH_CHARS or code > 0x7E or (code < 0x20 and ch not in "\t\n\r"):
            if code <= 0xFFFF:
                out.append(f"\\u{code:04x}")
            else:
                out.append(f"\\U{code:08x}")
        else:
            out.append(ch)
    return "".join(out)


def _char_script(ch: str) -> str:
    name = unicodedata.name(ch, "")
    if "LATIN" in name:
        return "LATIN"
    if "CYRILLIC" in name:
        return "CYRILLIC"
    if "GREEK" in name:
        return "GREEK"
    return ""


def scan_trojan_source(source, *, max_findings: int = 32) -> list[dict]:
    """Scan a committed Source for Bidi overrides, zero-width chars, and mixed-script homoglyphs."""
    findings: list[dict] = []
    lines = source.text.splitlines()
    for lineno, line in enumerate(lines, start=1):
        if len(findings) >= max_findings:
            break
        # 1. Check Bidi override / isolate controls (CVE-2021-42574)
        for col, ch in enumerate(line, start=1):
            if ch in BIDI_CONTROLS:
                findings.append({
                    "path": source.path,
                    "line": lineno,
                    "column": col,
                    "kind": "bidi_override",
                    "cve": "CVE-2021-42574",
                    "codepoint": f"U+{ord(ch):04X}",
                    "character_name": unicodedata.name(ch, "BIDI CONTROL"),
                    "escaped_line": escape_invisible(line.strip())[:160],
                    "evidence": [source.evidence(lineno, lineno)],
                })
                break
        if len(findings) >= max_findings:
            break
        # 2. Check zero-width / invisible characters (ignoring UTF-8 BOM at line 1 col 1)
        for col, ch in enumerate(line, start=1):
            if ch in ZERO_WIDTH_CHARS and not (lineno == 1 and col == 1 and ch == "\ufeff"):
                findings.append({
                    "path": source.path,
                    "line": lineno,
                    "column": col,
                    "kind": "zero_width",
                    "cve": "CVE-2021-42574",
                    "codepoint": f"U+{ord(ch):04X}",
                    "character_name": unicodedata.name(ch, "ZERO WIDTH CHAR"),
                    "escaped_line": escape_invisible(line.strip())[:160],
                    "evidence": [source.evidence(lineno, lineno)],
                })
                break
        if len(findings) >= max_findings:
            break
        # 3. Check mixed-script homoglyph identifiers (CVE-2021-42694)
        if not line.isascii():
            for match in _IDENT_RE.finditer(line):
                token = match.group(0)
                if token.isascii():
                    continue
                scripts = {_char_script(c) for c in token if c.isalpha()}
                scripts.discard("")
                if "LATIN" in scripts and len(scripts) >= 2:
                    findings.append({
                        "path": source.path,
                        "line": lineno,
                        "column": match.start() + 1,
                        "kind": "homoglyph_identifier",
                        "cve": "CVE-2021-42694",
                        "identifier": escape_invisible(token),
                        "scripts": sorted(scripts),
                        "escaped_line": escape_invisible(line.strip())[:160],
                        "evidence": [source.evidence(lineno, lineno)],
                    })
                    break
    return findings

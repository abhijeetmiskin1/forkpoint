"""Convert Forkpoint behavioral audit reports into SARIF 2.1.0 for CI/CD code scanning."""

import hashlib

from . import __version__


SARIF_SCHEMA = "https://json.schemastore.org/sarif-2.1.0.json"

RULES = [
    {
        "id": "FP001", "name": "CommitBehavioralRegression",
        "shortDescription": {"text": "Behavioral change between committed main~1 and main"},
        "defaultConfiguration": {"level": "warning"},
    },
    {
        "id": "FP002", "name": "IdempotenceCounterexample",
        "shortDescription": {"text": "Repeated event alters transition state within bounded prefix"},
        "defaultConfiguration": {"level": "warning"},
    },
    {
        "id": "FP003", "name": "CrossFunctionComposedWitness",
        "shortDescription": {"text": "Cross-function guard boundary witness"},
        "defaultConfiguration": {"level": "note"},
    },
    {
        "id": "FP004", "name": "StatefulDistinguishingWitness",
        "shortDescription": {"text": "Shortest distinguishing sequence for stateful transition"},
        "defaultConfiguration": {"level": "note"},
    },
    {
        "id": "FP005", "name": "BoundaryGuardWitness",
        "shortDescription": {"text": "Strict vs. inclusive numeric boundary witness"},
        "defaultConfiguration": {"level": "note"},
    },
    {
        "id": "FP006", "name": "CommutativityViolation",
        "shortDescription": {"text": "Swapping two events alters the final transition state"},
        "defaultConfiguration": {"level": "warning"},
    },
    {
        "id": "FP007", "name": "DeadStateDetected",
        "shortDescription": {"text": "Declared literal return state is unreachable within bounded BFS"},
        "defaultConfiguration": {"level": "warning"},
    },
    {
        "id": "FP008", "name": "BehavioralContractViolation",
        "shortDescription": {"text": "Committed code violated a declarative safety, liveness, monotonicity, or boundary contract"},
        "defaultConfiguration": {"level": "error"},
    },
    {
        "id": "FP009", "name": "TrojanSourceUnicodeAttack",
        "shortDescription": {"text": "Suspicious Unicode bidi control character or mixed-script homoglyph identifier (CVE-2021-42574 / CVE-2021-42694)"},
        "defaultConfiguration": {"level": "error"},
    },
    {
        "id": "FP010", "name": "CatastrophicBacktrackingReDoS",
        "shortDescription": {"text": "Regular expression literal exhibits nested quantifier or overlapping alternation ReDoS risk"},
        "defaultConfiguration": {"level": "warning"},
    },
]


def render_audit_sarif(report: dict) -> dict:
    """Emit a GitHub Code Scanning-compatible SARIF 2.1.0 document."""
    results = []

    def _add(rule_id: str, level: str, path: str, start_line: int, message: str):
        line = max(1, int(start_line or 1))
        fp = hashlib.sha256(f"{rule_id}:{path}:{line}:{message}".encode("utf-8")).hexdigest()[:32]
        results.append({
            "ruleId": rule_id,
            "level": level,
            "message": {"text": message},
            "locations": [{
                "physicalLocation": {
                    "artifactLocation": {"uri": path},
                    "region": {"startLine": line},
                }
            }],
            "partialFingerprints": {"primaryLocationLineHash": fp},
        })

    for reg in report.get("historical_regressions", []):
        _add("FP001", "warning", reg["path"], 1,
             f"Function `{reg['function']}` changed behavior on {reg['events']!r}: "
             f"{reg['previous_trace']!r} -> {reg['current_trace']!r}.")
    for idem in report.get("idempotence_findings", []):
        if idem["status"] == "counterexample":
            line = idem["evidence"][0]["start_line"] if idem.get("evidence") else 1
            _add("FP002", "warning", idem["path"], line,
                 f"Function `{idem['function']}` is not idempotent on {idem['events']!r} -> {idem['trace']!r}.")
    for cw in report.get("composed_witnesses", []):
        line = cw["evidence"][0]["start_line"] if cw.get("evidence") else 1
        _add("FP003", "note", cw["path"], line,
             f"Composed witness `{cw['function']}({cw['argument']!r})` returns {cw['expected']!r} (rival: {cw['alternative']!r}).")
    for sw in report.get("stateful_witnesses", []):
        line = sw["evidence"][0]["start_line"] if sw.get("evidence") else 1
        _add("FP004", "note", sw["path"], line,
             f"Stateful witness `{sw['function']}` on {sw['events']!r} distinguishes {sw['hypothesis']} "
             f"({sw['expected']!r} vs {sw['alternative']!r}).")
    for bw in report.get("boundary_witnesses", []):
        _add("FP005", "note", bw["path"], bw.get("line", 1),
             f"{bw['language']} guard `{bw['parameter']} {bw['comparison']} {bw['argument']}`: "
             f"expected {bw['expected']!r} vs rival {bw['alternative']!r}.")
    for cf in report.get("commutativity_findings", []):
        if cf["status"] == "counterexample":
            line = cf["evidence"][0]["start_line"] if cf.get("evidence") else 1
            _add("FP006", "warning", cf["path"], line,
                 f"Function `{cf['function']}` is order-dependent: {cf['order_ab']!r} -> {cf['trace_ab'][-1]!r} "
                 f"vs {cf['order_ba']!r} -> {cf['trace_ba'][-1]!r}.")
    for rf in report.get("reachability_findings", []):
        if rf["status"] == "dead_states_detected":
            line = rf["evidence"][0]["start_line"] if rf.get("evidence") else 1
            _add("FP007", "warning", rf["path"], line,
                 f"Function `{rf['function']}` has unreachable declared states: {rf['unreachable_declared_states']!r}.")
    for cv in report.get("contract_violations", []):
        line = cv["evidence"][0]["start_line"] if cv.get("evidence") else 1
        _add("FP008", "error", cv.get("path", "unknown"), line,
             f"Contract `{cv['rule_id']}` ({cv['kind']}) violated in `{cv['function']}`: {cv['reason']}")
    for ts in report.get("trojan_source_findings", []):
        _add("FP009", "error", str(ts.get("path", "unknown")), int(ts.get("line", 1) or 1),
             f"Trojan Source ({ts.get('cve', 'Unicode')}) {ts.get('kind', 'unicode')}: {ts.get('escaped_line', '')}")
    for rd in report.get("redos_findings", []):
        _add("FP010", "warning", str(rd.get("path", "unknown")), int(rd.get("line", 1) or 1),
             f"ReDoS ({rd.get('kind', 'regex')}) in `{rd.get('call', 'regex')}` pattern `{rd.get('pattern', '')}`: {rd.get('reason', '')}")

    return {
        "$schema": SARIF_SCHEMA,
        "version": "2.1.0",
        "runs": [{
            "tool": {
                "driver": {
                    "name": "Forkpoint",
                    "version": __version__,
                    "rules": RULES,
                }
            },
            "results": results,
        }],
    }

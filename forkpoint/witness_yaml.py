"""SV-COMP 2.0 YAML Verification Witness exporter (pure Python 3.11 stdlib, zero external dependencies)."""

from datetime import datetime, timezone
import hashlib
import json
from typing import Any

from . import __version__


def _yaml_quote(value: Any) -> str:
    """Safely encode a scalar value as YAML 1.2 (JSON subset is valid YAML 1.2)."""
    return json.dumps(value, ensure_ascii=True, allow_nan=False)


def render_svcomp_witness_yaml(report: dict) -> str:
    """Render Forkpoint findings as an SV-COMP Verification Witnesses 2.0 YAML document.

    Follows the format_version "2.0" structure from Software Verification Witnesses 2.0
    (SPIN 2024 / SV-COMP 2025-2026) with metadata, input_file_hashes, and waypoint entries.
    """
    repo = str(report.get("repo", "unknown"))
    revision = str(report.get("revision", ""))
    audit_sha = str(report.get("audit_sha256", ""))
    created = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")

    entries: list[dict] = []

    # 1. Boundary witnesses -> correctness/violation waypoints
    for bw in report.get("boundary_witnesses", []):
        path = str(bw.get("path", "unknown"))
        line = int(bw.get("line", 1) or 1)
        param = str(bw.get("parameter", "x"))
        cmp_op = str(bw.get("comparison", ">="))
        arg = bw.get("argument")
        entries.append({
            "entry_type": "violation_sequence" if bw.get("branch_only") else "invariant_set",
            "path": path,
            "line": line,
            "function": str(bw.get("function", "")),
            "language": str(bw.get("language", "Python")),
            "constraint": f"{param} == {arg} (guard: {param} {cmp_op} {arg}; expected={bw.get('expected')!r}, rival={bw.get('alternative')!r})",
            "action": "follow",
        })

    # 2. Historical commit regressions -> violation_sequence waypoints
    for reg in report.get("historical_regressions", []):
        entries.append({
            "entry_type": "violation_sequence",
            "path": str(reg.get("path", "unknown")),
            "line": 1,
            "function": str(reg.get("function", "")),
            "language": "Python",
            "constraint": f"initial={reg.get('initial')!r}, events={reg.get('events')!r}, prev={reg.get('previous_trace')!r}, curr={reg.get('current_trace')!r}",
            "action": "follow",
        })

    # 3. Invariant counterexamples (idempotence / commutativity / dead states)
    for idem in report.get("idempotence_findings", []):
        if idem.get("status") == "counterexample":
            ev = idem.get("evidence") or []
            line = int(ev[0].get("start_line", 1) or 1) if ev and isinstance(ev[0], dict) else 1
            entries.append({
                "entry_type": "violation_sequence",
                "path": str(idem.get("path", "unknown")),
                "line": max(1, line),
                "function": str(idem.get("function", "")),
                "language": "Python",
                "constraint": f"idempotence_counterexample: events={idem.get('events')!r} -> trace={idem.get('trace')!r}",
                "action": "follow",
            })
    for comm in report.get("commutativity_findings", []):
        if comm.get("status") == "counterexample":
            ev = comm.get("evidence") or []
            line = int(ev[0].get("start_line", 1) or 1) if ev and isinstance(ev[0], dict) else 1
            entries.append({
                "entry_type": "violation_sequence",
                "path": str(comm.get("path", "unknown")),
                "line": max(1, line),
                "function": str(comm.get("function", "")),
                "language": "Python",
                "constraint": f"commutativity_counterexample: {comm.get('order_ab')!r} vs {comm.get('order_ba')!r}",
                "action": "follow",
            })
    for rf in report.get("reachability_findings", []):
        if rf.get("status") == "dead_states_detected":
            ev = rf.get("evidence") or []
            line = int(ev[0].get("start_line", 1) or 1) if ev and isinstance(ev[0], dict) else 1
            entries.append({
                "entry_type": "violation_sequence",
                "path": str(rf.get("path", "unknown")),
                "line": max(1, line),
                "function": str(rf.get("function", "")),
                "language": "Python",
                "constraint": f"unreachable_declared_states={rf.get('unreachable_declared_states')!r}",
                "action": "follow",
            })

    # 4. Security findings (Trojan Source & ReDoS)
    for ts in report.get("trojan_source_findings", []):
        entries.append({
            "entry_type": "violation_sequence",
            "path": str(ts.get("path", "unknown")),
            "line": int(ts.get("line", 1) or 1),
            "function": "",
            "language": "Unicode",
            "constraint": f"{ts.get('cve', 'CVE-2021-42574')}: {ts.get('kind', 'unicode')} at col {ts.get('column', 1)}",
            "action": "follow",
        })
    for rd in report.get("redos_findings", []):
        entries.append({
            "entry_type": "violation_sequence",
            "path": str(rd.get("path", "unknown")),
            "line": int(rd.get("line", 1) or 1),
            "function": str(rd.get("function", "")),
            "language": str(rd.get("language", "Python")),
            "constraint": f"redos_{rd.get('kind', 'nested_quantifier')}: {rd.get('pattern', '')}",
            "action": "follow",
        })

    lines = [
        "# SV-COMP Verification Witnesses 2.0 export generated by Forkpoint (zero-execution static verifier)",
        f"# audit_sha256: {audit_sha}",
    ]
    if not entries:
        lines.append("[]")
        return "\n".join(lines) + "\n"

    for idx, entry in enumerate(entries, start=1):
        uuid_seed = f"{audit_sha}:{idx}:{entry['path']}:{entry['line']}:{entry['constraint']}"
        digest = hashlib.sha256(uuid_seed.encode("utf-8")).hexdigest()
        entry_uuid = f"{digest[:8]}-{digest[8:12]}-4{digest[13:16]}-8{digest[17:20]}-{digest[20:32]}"
        lines.extend([
            f"- entry_type: {_yaml_quote(entry['entry_type'])}",
            "  metadata:",
            '    format_version: "2.0"',
            f"    uuid: {_yaml_quote(entry_uuid)}",
            f"    creation_time: {_yaml_quote(created)}",
            "    producer:",
            '      name: "Forkpoint"',
            f"      version: {_yaml_quote(__version__)}",
            "    task:",
            "      input_files:",
            f"        - {_yaml_quote(entry['path'])}",
            "      input_file_hashes:",
            f"        {_yaml_quote(entry['path'])}: {_yaml_quote(audit_sha or revision)}",
            f"      specification: {_yaml_quote(f'forkpoint:{repo}@{revision[:12]}')}",
            f"      data_model: {_yaml_quote(entry['language'])}",
            "  content:",
            "    - waypoint:",
            '        type: "assumption"',
            f"        action: {_yaml_quote(entry['action'])}",
            "        constraint:",
            f"          value: {_yaml_quote(entry['constraint'])}",
            '          format: "forkpoint_witness_v1"',
            "        location:",
            f"          file_name: {_yaml_quote(entry['path'])}",
            f"          line: {entry['line']}",
            f"          function: {_yaml_quote(entry['function'])}",
        ])
    return "\n".join(lines) + "\n"

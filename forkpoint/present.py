"""Zero-dependency visual and CI presenters for Forkpoint audit reports.

Outputs reviewer-ready GitHub PR Markdown, Mermaid stateDiagram-v2 graphs,
CSV tables, shields-style SVG status badges, and 1200x630 README share cards.
"""

import argparse
from collections import Counter
import csv
import html
import io
import json
from pathlib import Path
import re


def _mermaid_id(raw: object) -> str:
    text = re.sub(r"[^A-Za-z0-9_]", "_", str(raw))
    if not text or text[0].isdigit():
        text = f"s_{text}"
    return text[:40]


def _mermaid_label(raw: object) -> str:
    return str(raw).replace('"', "'").replace("\n", " ")[:48]


def _md_cell(raw: object) -> str:
    return str(raw).replace("|", "\\|").replace("\n", " ").strip()


def _invariant_count(report: dict) -> int:
    summary = report.get("summary", {})
    scorecard = report.get("scorecard", {})
    return int(scorecard.get(
        "total_invariant_violations",
        summary.get("idempotence_counterexamples", 0)
        + summary.get("commutativity_counterexamples", 0)
        + summary.get("dead_state_functions", 0),
    ))


def _issue_total(report: dict) -> int:
    summary = report.get("summary", {})
    return (
        _invariant_count(report)
        + int(summary.get("historical_regressions", 0))
        + int(summary.get("contract_violations", 0))
        + int(summary.get("trojan_source_findings", 0))
        + int(summary.get("redos_findings", 0))
    )


def render_pr_markdown(report: dict) -> str:
    """Render a GitHub PR comment / Actions Job Summary Markdown report."""
    repo = str(report.get("repo", "unknown"))
    rev = str(report.get("revision", ""))[:12] or "unknown"
    sha = str(report.get("audit_sha256", ""))[:16]
    langs = ", ".join(report.get("languages", [])) or "None"
    summary = report.get("summary", {})
    invariants = _invariant_count(report)
    issues = _issue_total(report)
    from .baseline import compute_health_score
    health = compute_health_score(report)
    status_label = "PASS (0 blocking findings)" if issues == 0 else f"REVIEW ({issues} finding(s) flagged)"
    elapsed = report.get("telemetry", {}).get("elapsed_ms", 0)

    lines = [
        f"## Forkpoint Behavioral Audit — `{_md_cell(repo)}`",
        "",
        f"**Status:** {status_label} · **Health:** `{health['score']}/100 ({health['grade']})` · "
        f"**Commit:** `{_md_cell(rev)}` · **Languages:** {_md_cell(langs)} · **Elapsed:** `{elapsed} ms`",
        "",
        "| Metric | Count |",
        "| :--- | ---: |",
        f"| Boundary Witnesses | {summary.get('boundary_witnesses', 0)} |",
        f"| Stateful Witnesses | {summary.get('stateful_witnesses', 0)} |",
        f"| Cross-Function Composed Witnesses | {summary.get('composed_witnesses', 0)} |",
        f"| Invariant Violations (Idempotence / Commutativity / Dead States) | {invariants} |",
        f"| Commit Regressions | {summary.get('historical_regressions', 0)} |",
        f"| Contract Violations | {summary.get('contract_violations', 0)} |",
        f"| Trojan Source Findings | {summary.get('trojan_source_findings', 0)} |",
        f"| Static ReDoS Findings | {summary.get('redos_findings', 0)} |",
        f"| Files Indexed | {report.get('files_indexed', 0)} |",
        "",
    ]

    contracts = report.get("contract_violations", [])
    if contracts:
        lines.append(f"<details open><summary><strong>Contract Violations ({len(contracts)})</strong></summary>\n")
        lines.append("| Rule | File | Function | Reason |")
        lines.append("| :--- | :--- | :--- | :--- |")
        for cv in contracts:
            lines.append(
                f"| `{_md_cell(cv.get('rule_id', ''))}` | `{_md_cell(cv.get('path', ''))}` "
                f"| `{_md_cell(cv.get('function', ''))}` | {_md_cell(cv.get('reason', ''))} |"
            )
        lines.append("\n</details>\n")

    trojan = report.get("trojan_source_findings", [])
    if trojan:
        lines.append(f"<details open><summary><strong>Trojan Source Findings ({len(trojan)})</strong></summary>\n")
        lines.append("| CVE | File:Line | Kind | Escaped Preview |")
        lines.append("| :--- | :--- | :--- | :--- |")
        for ts in trojan:
            lines.append(
                f"| `{_md_cell(ts.get('cve', 'Unicode'))}` | `{_md_cell(ts.get('path', ''))}:{ts.get('line', 0)}` "
                f"| `{_md_cell(ts.get('kind', ''))}` | `{_md_cell(ts.get('escaped_line', ''))}` |"
            )
        lines.append("\n</details>\n")

    redos = report.get("redos_findings", [])
    if redos:
        lines.append(f"<details open><summary><strong>Static ReDoS Findings ({len(redos)})</strong></summary>\n")
        lines.append("| Language | File:Line | Call | Pattern | Reason |")
        lines.append("| :--- | :--- | :--- | :--- | :--- |")
        for rd in redos:
            lines.append(
                f"| {_md_cell(rd.get('language', ''))} | `{_md_cell(rd.get('path', ''))}:{rd.get('line', 0)}` "
                f"| `{_md_cell(rd.get('call', ''))}` | `{_md_cell(rd.get('pattern', ''))}` | {_md_cell(rd.get('reason', ''))} |"
            )
        lines.append("\n</details>\n")

    regs = report.get("historical_regressions", [])
    if regs:
        lines.append(f"<details open><summary><strong>Commit Regressions ({len(regs)})</strong></summary>\n")
        lines.append("| File | Function | Events | Previous Trace | Current Trace |")
        lines.append("| :--- | :--- | :--- | :--- | :--- |")
        for reg in regs:
            lines.append(
                f"| `{_md_cell(reg.get('path', ''))}` | `{_md_cell(reg.get('function', ''))}` "
                f"| `{_md_cell(reg.get('events', []))}` | `{_md_cell(reg.get('previous_trace', []))}` "
                f"| `{_md_cell(reg.get('current_trace', []))}` |"
            )
        lines.append("\n</details>\n")

    stateful = report.get("stateful_witnesses", [])
    if stateful:
        lines.append(f"<details><summary><strong>Stateful Witnesses ({len(stateful)})</strong></summary>\n")
        lines.append("| File | Function | Hypothesis | Events | Reference | Rival |")
        lines.append("| :--- | :--- | :--- | :--- | :--- | :--- |")
        for sw in stateful:
            lines.append(
                f"| `{_md_cell(sw.get('path', ''))}` | `{_md_cell(sw.get('function', ''))}` "
                f"| `{_md_cell(sw.get('hypothesis', ''))}` | `{_md_cell(sw.get('events', []))}` "
                f"| `{_md_cell(sw.get('reference_trace', []))}` | `{_md_cell(sw.get('alternative_trace', []))}` |"
            )
        lines.append("\n</details>\n")

    boundaries = report.get("boundary_witnesses", [])
    if boundaries:
        lines.append(f"<details><summary><strong>Boundary Witnesses ({len(boundaries)})</strong></summary>\n")
        lines.append("| Language | File:Line | Function | Guard | Expected | Rival |")
        lines.append("| :--- | :--- | :--- | :--- | :--- | :--- |")
        for bw in boundaries[:50]:
            guard = f"{bw.get('parameter', '')} {bw.get('comparison', '')} {bw.get('argument', '')}"
            lines.append(
                f"| {_md_cell(bw.get('language', ''))} | `{_md_cell(bw.get('path', ''))}:{bw.get('line', '')}` "
                f"| `{_md_cell(bw.get('function', ''))}` | `{_md_cell(guard)}` "
                f"| `{_md_cell(repr(bw.get('expected')))}` | `{_md_cell(repr(bw.get('alternative')))}` |"
            )
        if len(boundaries) > 50:
            lines.append(f"\n_Showing first 50 of {len(boundaries)} boundary witnesses._")
        lines.append("\n</details>\n")

    lines.append(
        f"_Assurance Boundary: Verified statically on committed Git HEAD with zero candidate code execution. "
        f"Audit SHA-256: `{sha}...`_"
    )
    return "\n".join(lines) + "\n"


def render_mermaid_diagrams(report: dict) -> str:
    """Export Mermaid stateDiagram-v2 blocks for stateful witnesses and commit regressions."""
    blocks = []

    for sw in report.get("stateful_witnesses", []):
        title = f"{sw.get('path', '')} :: {sw.get('function', '')} ({sw.get('hypothesis', '')})"
        lines = [f"%% {title}", "stateDiagram-v2", "    direction LR"]
        prev = sw.get("initial")
        prev_id = _mermaid_id(prev)
        lines.append(f'    state "{_mermaid_label(prev)}" as {prev_id}')
        lines.append(f"    [*] --> {prev_id}")
        events = sw.get("events") or []
        ref_trace = sw.get("reference_trace") or []
        alt_trace = sw.get("alternative_trace") or []
        for idx, ev in enumerate(events):
            ref_s = ref_trace[idx] if idx < len(ref_trace) else "?"
            ref_id = _mermaid_id(ref_s)
            lines.append(f'    state "{_mermaid_label(ref_s)}" as {ref_id}')
            lines.append(f"    {prev_id} --> {ref_id} : {_mermaid_label(ev)}")
            if idx < len(alt_trace) and alt_trace[idx] != ref_s:
                alt_s = alt_trace[idx]
                alt_id = _mermaid_id(f"rival_{idx}_{alt_s}")
                lines.append(f'    state "Rival: {_mermaid_label(alt_s)}" as {alt_id}')
                lines.append(f"    {prev_id} --> {alt_id} : {_mermaid_label(ev)} (rival)")
            prev_id = ref_id
        blocks.append("```mermaid\n" + "\n".join(lines) + "\n```")

    for reg in report.get("historical_regressions", []):
        title = (
            f"Regression {reg.get('path', '')} :: {reg.get('function', '')} "
            f"({str(reg.get('previous_revision', ''))[:8]} -> {str(reg.get('current_revision', ''))[:8]})"
        )
        lines = [f"%% {title}", "stateDiagram-v2", "    direction LR"]
        prev_s = reg.get("initial")
        prev_id = _mermaid_id(prev_s)
        lines.append(f'    state "{_mermaid_label(prev_s)}" as {prev_id}')
        lines.append(f"    [*] --> {prev_id}")
        events = reg.get("events") or []
        cur_trace = reg.get("current_trace") or []
        old_trace = reg.get("previous_trace") or []
        for idx, ev in enumerate(events):
            cur_s = cur_trace[idx] if idx < len(cur_trace) else "?"
            cur_id = _mermaid_id(f"cur_{idx}_{cur_s}")
            lines.append(f'    state "{_mermaid_label(cur_s)}" as {cur_id}')
            lines.append(f"    {prev_id} --> {cur_id} : {_mermaid_label(ev)} (curr)")
            if idx < len(old_trace) and old_trace[idx] != cur_s:
                old_s = old_trace[idx]
                old_id = _mermaid_id(f"prev_{idx}_{old_s}")
                lines.append(f'    state "Prev: {_mermaid_label(old_s)}" as {old_id}')
                lines.append(f"    {prev_id} --> {old_id} : {_mermaid_label(ev)} (prev)")
            prev_id = cur_id
        blocks.append("```mermaid\n" + "\n".join(lines) + "\n```")

    if not blocks:
        return "%% No stateful witnesses or historical regressions available for Mermaid export.\n"
    return "\n\n".join(blocks) + "\n"


def render_findings_csv(report: dict) -> str:
    """Export all behavioral audit findings as a flat RFC-4180 CSV."""
    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(["category", "language", "path", "line", "function", "detail", "expected", "alternative"])
    for bw in report.get("boundary_witnesses", []):
        guard = f"{bw.get('parameter', '')} {bw.get('comparison', '')} {bw.get('argument', '')}"
        writer.writerow(["boundary", bw.get("language", ""), bw.get("path", ""), bw.get("line", ""),
                         bw.get("function", ""), guard, repr(bw.get("expected")), repr(bw.get("alternative"))])
    for sw in report.get("stateful_witnesses", []):
        writer.writerow(["stateful", "Python", sw.get("path", ""), "", sw.get("function", ""),
                         f"{sw.get('hypothesis', '')}: {sw.get('events', [])}",
                         repr(sw.get("reference_trace")), repr(sw.get("alternative_trace"))])
    for cw in report.get("composed_witnesses", []):
        writer.writerow(["composed", "Python", cw.get("path", ""), "", cw.get("function", ""),
                         f"arg={cw.get('argument')}", repr(cw.get("expected")), repr(cw.get("alternative"))])
    for reg in report.get("historical_regressions", []):
        writer.writerow(["regression", "Python", reg.get("path", ""), "", reg.get("function", ""),
                         f"events={reg.get('events', [])}", repr(reg.get("previous_trace")), repr(reg.get("current_trace"))])
    for cv in report.get("contract_violations", []):
        writer.writerow(["contract", "", cv.get("path", ""), "", cv.get("function", ""),
                         cv.get("reason", ""), cv.get("rule_id", ""), cv.get("status", "")])
    for idem in report.get("idempotence_findings", []):
        if idem.get("status") == "counterexample":
            writer.writerow(["idempotence", "Python", idem.get("path", ""), "", idem.get("function", ""),
                             f"events={idem.get('events', [])}", repr(idem.get("trace")), "counterexample"])
    for cf in report.get("commutativity_findings", []):
        if cf.get("status") == "counterexample":
            writer.writerow(["commutativity", "Python", cf.get("path", ""), "", cf.get("function", ""),
                             f"{cf.get('order_ab')} vs {cf.get('order_ba')}",
                             repr(cf.get("trace_ab")), repr(cf.get("trace_ba"))])
    for rf in report.get("reachability_findings", []):
        if rf.get("status") == "dead_states_detected":
            writer.writerow(["dead_state", "Python", rf.get("path", ""), "", rf.get("function", ""),
                             f"unreachable={rf.get('unreachable_declared_states')}",
                             repr(rf.get("reachable_states")), "dead_states_detected"])
    for ts in report.get("trojan_source_findings", []):
        writer.writerow(["trojan_source", "Unicode", ts.get("path", ""), ts.get("line", ""),
                         ts.get("kind", ""), ts.get("escaped_line", ""), ts.get("cve", ""), "error"])
    for rd in report.get("redos_findings", []):
        writer.writerow(["redos", rd.get("language", ""), rd.get("path", ""), rd.get("line", ""),
                         rd.get("call", ""), rd.get("reason", ""), rd.get("pattern", ""), rd.get("kind", "")])
    return buf.getvalue()


def render_status_badge_svg(report: dict) -> str:
    """Render a crisp shields-style SVG status badge suitable for README embeds."""
    issues = _issue_total(report)
    total_w = int(report.get("scorecard", {}).get("total_witnesses", 0))
    label = "forkpoint"
    if issues == 0:
        right = f"verified · {total_w}w"
        color = "#059669"
    else:
        right = f"{issues} issue{'s' if issues != 1 else ''} · {total_w}w"
        color = "#e11d48"
    lw = max(72, len(label) * 7 + 16)
    rw = max(84, len(right) * 7 + 16)
    tw = lw + rw
    esc = html.escape
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{tw}" height="22" role="img" '
        f'aria-label="{esc(label)}: {esc(right)}">'
        f'<linearGradient id="s" x2="0" y2="100%">'
        f'<stop offset="0" stop-color="#fff" stop-opacity=".12"/>'
        f'<stop offset="1" stop-opacity=".14"/></linearGradient>'
        f'<clipPath id="r"><rect width="{tw}" height="22" rx="5" fill="#fff"/></clipPath>'
        f'<g clip-path="url(#r)">'
        f'<rect width="{lw}" height="22" fill="#111827"/>'
        f'<rect x="{lw}" width="{rw}" height="22" fill="{color}"/>'
        f'<rect width="{tw}" height="22" fill="url(#s)"/></g>'
        f'<g fill="#fff" text-anchor="middle" font-family="Verdana,Geneva,DejaVu Sans,sans-serif" '
        f'font-size="11" font-weight="600">'
        f'<text x="{lw / 2}" y="15" fill="#f8e396">{esc(label)}</text>'
        f'<text x="{lw + rw / 2}" y="15">{esc(right)}</text></g></svg>'
    )


def render_share_card_svg(report: dict) -> str:
    """Render a 1200x630 OpenGraph / README visual summary share card SVG."""
    esc = html.escape
    repo = esc(str(report.get("repo", "unknown"))[:32])
    rev = esc(str(report.get("revision", ""))[:12] or "HEAD")
    sha = esc(str(report.get("audit_sha256", ""))[:20])
    summary = report.get("summary", {})
    langs = list(report.get("languages", [])) or ["Polyglot"]
    invariants = _invariant_count(report)
    issues = _issue_total(report)
    from .baseline import compute_health_score
    health = compute_health_score(report)
    accent = "#10b981" if issues == 0 else "#f43f5e"
    status_txt = "VERIFIED · ZERO BLOCKING ISSUES" if issues == 0 else f"REVIEW · {issues} BLOCKING FINDING(S)"
    health_txt = f"HEALTH {health['score']}/100 ({health['grade']})"

    lang_counts = Counter(bw.get("language", "Other") for bw in report.get("boundary_witnesses", []))
    pills = []
    px = 72
    for name in langs[:7]:
        cnt = lang_counts.get(name)
        text = f"{name} ({cnt})" if cnt else name
        pw = max(78, len(text) * 9 + 28)
        if px + pw > 1128:
            break
        pills.append(
            f'<rect x="{px}" y="220" width="{pw}" height="36" rx="18" fill="#1e293b" stroke="#334155" stroke-width="1.5"/>'
            f'<text x="{px + pw / 2}" y="243" text-anchor="middle" fill="#f8fafc" '
            f'font-family="SF Pro Text,Inter,sans-serif" font-size="14" font-weight="600">{esc(text)}</text>'
        )
        px += pw + 12

    kpis = [
        ("BOUNDARY WITNESSES", summary.get("boundary_witnesses", 0), "#38bdf8"),
        ("STATEFUL WITNESSES", summary.get("stateful_witnesses", 0), "#d4af37"),
        ("INVARIANT VIOLATIONS", invariants, "#f59e0b" if invariants else "#10b981"),
        ("COMMIT REGRESSIONS", summary.get("historical_regressions", 0), "#f43f5e" if summary.get("historical_regressions", 0) else "#10b981"),
    ]
    cards = []
    for i, (lbl, val, col) in enumerate(kpis):
        x = 72 + i * 268
        cards.append(
            f'<rect x="{x}" y="302" width="248" height="162" rx="18" fill="#0f172a" stroke="#1e293b" stroke-width="2"/>'
            f'<rect x="{x + 24}" y="326" width="44" height="5" rx="2.5" fill="{col}"/>'
            f'<text x="{x + 24}" y="408" fill="#f8fafc" font-family="SF Pro Display,Inter,sans-serif" '
            f'font-size="56" font-weight="800">{val}</text>'
            f'<text x="{x + 24}" y="440" fill="#94a3b8" font-family="SF Pro Text,Inter,sans-serif" '
            f'font-size="12" font-weight="700" letter-spacing="1.2">{esc(lbl)}</text>'
        )

    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" width="1200" height="630" viewBox="0 0 1200 630" '
        f'role="img" aria-label="Forkpoint Behavioral Audit Share Card for {repo}">'
        f'<defs>'
        f'<linearGradient id="bg" x1="0" y1="0" x2="1" y2="1">'
        f'<stop offset="0%" stop-color="#070b14"/><stop offset="55%" stop-color="#0f172a"/>'
        f'<stop offset="100%" stop-color="#111827"/></linearGradient>'
        f'<linearGradient id="rgb" x1="0" y1="0" x2="1" y2="0">'
        f'<stop offset="0%" stop-color="#ff3b82"/><stop offset="28%" stop-color="#d4af37"/>'
        f'<stop offset="60%" stop-color="#00d68f"/><stop offset="100%" stop-color="#38bdf8"/></linearGradient>'
        f'</defs>'
        f'<rect width="1200" height="630" fill="url(#bg)"/>'
        f'<rect width="1200" height="8" fill="url(#rgb)"/>'
        f'<rect x="72" y="56" width="232" height="32" rx="16" fill="#1e293b" stroke="#d4af37" stroke-width="1.2"/>'
        f'<text x="188" y="77" text-anchor="middle" fill="#f8e396" font-family="SF Pro Text,Inter,sans-serif" '
        f'font-size="12" font-weight="700" letter-spacing="1.4">FORKPOINT · ZERO EXECUTION</text>'
        f'<rect x="828" y="56" width="300" height="32" rx="16" fill="{accent}" fill-opacity="0.18" stroke="{accent}" stroke-width="1.2"/>'
        f'<text x="978" y="77" text-anchor="middle" fill="{accent}" font-family="SF Pro Text,Inter,sans-serif" '
        f'font-size="11.5" font-weight="700" letter-spacing="0.9">{esc(status_txt)}</text>'
        f'<text x="72" y="152" fill="#ffffff" font-family="SF Pro Display,Inter,sans-serif" '
        f'font-size="54" font-weight="800" letter-spacing="-1.2">{repo}</text>'
        f'<text x="72" y="190" fill="#94a3b8" font-family="SF Mono,ui-monospace,monospace" font-size="18">'
        f'commit {rev}  ·  {report.get("files_indexed", 0)} files indexed</text>'
        f'{"".join(pills)}'
        f'{"".join(cards)}'
        f'<line x1="72" y1="530" x2="1128" y2="530" stroke="#1e293b" stroke-width="1.5"/>'
        f'<text x="72" y="572" fill="#64748b" font-family="SF Mono,ui-monospace,monospace" font-size="15">'
        f'SHA-256 SEAL: {sha}...</text>'
        f'<text x="1128" y="572" text-anchor="end" fill="#d4af37" font-family="SF Pro Text,Inter,sans-serif" '
        f'font-size="15" font-weight="700">{esc(health_txt)}  ·  Forkpoint Verification</text>'
        f'</svg>'
    )


def main():
    from . import __version__

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--version", action="version", version=f"forkpoint {__version__}")
    parser.add_argument("audit_json", type=Path, help="Path to a Forkpoint audit JSON report")
    parser.add_argument("--format", choices=("markdown", "mermaid", "badge", "card", "csv"), default="markdown")
    parser.add_argument("--out", type=Path, help="optional output file path")
    args = parser.parse_args()
    report = json.loads(args.audit_json.read_text(encoding="utf-8"))
    renderers = {
        "markdown": render_pr_markdown,
        "mermaid": render_mermaid_diagrams,
        "badge": render_status_badge_svg,
        "card": render_share_card_svg,
        "csv": render_findings_csv,
    }
    output = renderers[args.format](report)
    if args.out:
        args.out.write_text(output, encoding="utf-8")
        print(json.dumps({"status": "ok", "format": args.format, "out": str(args.out)}))
    else:
        print(output)


if __name__ == "__main__":
    main()

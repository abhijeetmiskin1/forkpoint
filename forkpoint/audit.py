"""Full-repository zero-execution behavioral audit and self-contained HTML dashboard."""

import argparse
from collections import Counter
import hashlib
import html
import json
import os
from pathlib import Path
import re
import sys
import time

from .attestation import sign_intoto_dsse, to_intoto_statement
from .baseline import compute_health_score
from .cache import cache_stats
from .chronograph import analyze_history
from .composition import composition_witnesses
from .contracts import check_contract
from .export import export_regression_tests
from .invariants import transition_commutativity, transition_idempotence, transition_reachability
from .language_semantics import language_witnesses
from .present import (
    render_findings_csv,
    render_mermaid_diagrams,
    render_pr_markdown,
    render_share_card_svg,
    render_status_badge_svg,
)
from .redos_audit import scan_redos_patterns
from .repo_intelligence import inspect_repository
from .repository import changed_paths_since, snapshot, snapshot_with_history
from .sarif import render_audit_sarif
from .stateful import stateful_witnesses
from .unicode_audit import scan_trojan_source
from .witness import witnesses
from .witness_yaml import render_svcomp_witness_yaml


def _seal(payload: dict) -> str:
    canonical = json.dumps(payload, sort_keys=True, ensure_ascii=True, separators=(",", ":"), allow_nan=False)
    return hashlib.sha256(canonical.encode("ascii")).hexdigest()


def audit_repository(repo_path: str | Path, *, authorized_root: str | Path,
                     include_composition: bool = True, include_history: bool = True,
                     contract: dict | None = None, diff_base: str | None = None) -> dict:
    """Run a complete zero-execution behavioral audit over committed Git HEAD."""
    started = time.perf_counter()
    repo_dir = Path(repo_path).absolute()
    auth_dir = Path(authorized_root).absolute()
    repo_spec = {"name": repo_dir.name, "path": str(repo_dir)}
    if include_history:
        committed, changed_paths, preloaded_history = snapshot_with_history(repo_spec, authorized_root=auth_dir)
    else:
        committed, changed_paths, preloaded_history = snapshot(repo_spec, authorized_root=auth_dir), frozenset(), {}
    if committed.head is None:
        return {
            "status": "unsupported",
            "reason": "Authorized committed Git main branch is unavailable.",
            "repo": repo_dir.name,
        }

    revision = committed.head["commit"]
    diff_scope = None
    active_sources = committed.sources
    if diff_base is not None:
        diff_info = changed_paths_since(repo_spec, diff_base, authorized_root=auth_dir)
        if diff_info is None:
            return {
                "status": "unsupported",
                "reason": f"Unable to resolve --diff-base revision '{diff_base}'.",
                "repo": repo_dir.name,
            }
        base_rev, head_rev, diff_changed = diff_info
        active_sources = tuple(src for src in committed.sources if src.path in diff_changed)
        diff_scope = {
            "base_ref": diff_base,
            "base_revision": base_rev,
            "head_revision": head_rev,
            "changed_files": sorted(diff_changed),
            "scoped_files_count": len(active_sources),
        }
    intelligence = inspect_repository(committed)
    py_sources = tuple(src for src in active_sources if src.path.endswith(".py"))

    boundaries = []
    stateful = []
    idempotence = []
    commutativity = []
    reachability = []
    regressions = []
    trojan_source = []
    redos_findings = []
    exported_tests = {}

    for src in active_sources:
        trojan_source.extend(scan_trojan_source(src))
        redos_findings.extend(scan_redos_patterns(src))
        if src.path.endswith(".py"):
            for w in witnesses(src):
                boundaries.append({
                    "path": src.path, "language": "Python", "function": w.function,
                    "parameter": w.parameter, "line": w.start, "comparison": w.comparison,
                    "argument": w.argument, "expected": w.expected, "alternative": w.alternative,
                    "branch_only": w.branch_only, "evidence": w.evidence,
                })
            for sw in stateful_witnesses(src, revision):
                stateful.append({
                    "id": sw.identifier, "path": src.path, "function": sw.function,
                    "hypothesis": sw.hypothesis.name, "initial": sw.initial,
                    "events": list(sw.events), "reference_trace": list(sw.reference_trace),
                    "alternative_trace": list(sw.alternative_trace),
                    "expected": sw.expected, "alternative": sw.alternative,
                    "evidence": list(sw.evidence_refs),
                })
            for finding in transition_idempotence(src, revision):
                if finding.status in {"counterexample", "observed_within_bounds"}:
                    idempotence.append({
                        "path": src.path, "function": finding.function,
                        "status": finding.status, "events": list(finding.events),
                        "trace": list(finding.trace), "checks": finding.checks,
                        "evidence": list(finding.evidence),
                    })
            for finding in transition_commutativity(src, revision):
                if finding.status in {"counterexample", "observed_within_bounds"}:
                    commutativity.append({
                        "path": src.path, "function": finding.function,
                        "status": finding.status, "order_ab": list(finding.order_ab),
                        "order_ba": list(finding.order_ba), "trace_ab": list(finding.trace_ab),
                        "trace_ba": list(finding.trace_ba), "checks": finding.checks,
                        "evidence": list(finding.evidence),
                    })
            for finding in transition_reachability(src, revision):
                if finding.status in {"dead_states_detected", "all_declared_reachable"}:
                    reachability.append({
                        "path": src.path, "function": finding.function,
                        "status": finding.status, "initial": finding.initial,
                        "reachable_states": list(finding.reachable_states),
                        "unreachable_declared_states": list(finding.unreachable_declared_states),
                        "explored_transitions": finding.explored_transitions,
                        "evidence": list(finding.evidence),
                    })
            if include_history and src.path in changed_paths:
                hist = analyze_history(
                    repo_spec, src.path, authorized_root=auth_dir,
                    preloaded_revisions=preloaded_history.get(src.path),
                )
                if hist.status == "analyzed":
                    for item in hist.findings:
                        if item.status == "changed":
                            regressions.append({
                                "path": src.path, "function": item.function,
                                "previous_revision": hist.previous_revision,
                                "current_revision": hist.current_revision,
                                "initial": item.initial, "events": list(item.events),
                                "previous_trace": list(item.previous_trace),
                                "current_trace": list(item.current_trace),
                                "domain": item.domain,
                            })
            reg_code = export_regression_tests(src, revision)
            if "def test_" in reg_code:
                exported_tests[src.path] = reg_code
        else:
            for lw in language_witnesses(src):
                boundaries.append({
                    "path": src.path, "language": lw.language, "function": lw.function,
                    "parameter": lw.parameter, "line": lw.start, "comparison": lw.comparison,
                    "argument": lw.argument, "expected": lw.expected, "alternative": lw.alternative,
                    "branch_only": lw.branch_only, "evidence": lw.evidence,
                })
            reg_code = export_regression_tests(src, revision)
            if reg_code:
                exported_tests[src.path] = reg_code

    composed = []
    if include_composition and py_sources:
        for cw in composition_witnesses(py_sources, revision):
            composed.append({
                "path": cw.source.path, "function": cw.function, "parameter": cw.parameter,
                "argument": cw.argument, "expected": cw.expected, "alternative": cw.alternative,
                "changed_guard": {
                    "path": cw.changed_guard.source.path, "line": cw.changed_guard.line,
                    "original": cw.changed_guard.original, "replacement": cw.changed_guard.replacement,
                } if cw.changed_guard else None,
                "reference_calls": [
                    {"path": c.summary.source.path, "function": c.summary.function,
                     "arguments": list(c.arguments), "result": c.result}
                    for c in cw.reference_calls
                ],
                "evidence": list(cw.evidence_refs),
            })

    contract_violations = []
    if contract:
        c_rep = check_contract(active_sources, revision, repo_dir.name, contract)
        contract_violations = [v for v in c_rep.verdicts if v["status"] == "violated"]

    elapsed_ms = round((time.perf_counter() - started) * 1000, 2)
    idem_violations = sum(1 for item in idempotence if item["status"] == "counterexample")
    comm_violations = sum(1 for item in commutativity if item["status"] == "counterexample")
    dead_state_fns = sum(1 for item in reachability if item["status"] == "dead_states_detected")
    languages_verified = sorted(
        {bw["language"] for bw in boundaries}
        | ({"Python"} if (stateful or composed or idempotence or commutativity or reachability) else set())
    )
    health = compute_health_score({"summary": {
        "contract_violations": len(contract_violations),
        "trojan_source_findings": len(trojan_source),
        "redos_findings": len(redos_findings),
        "historical_regressions": len(regressions),
        "dead_state_functions": dead_state_fns,
        "commutativity_counterexamples": comm_violations,
        "idempotence_counterexamples": idem_violations,
    }})
    payload = {
        "status": "audited",
        "repo": repo_dir.name,
        "revision": revision,
        "languages": [sym.name for sym in intelligence.languages],
        "files_indexed": len(active_sources),
        "summary": {
            "boundary_witnesses": len(boundaries),
            "stateful_witnesses": len(stateful),
            "composed_witnesses": len(composed),
            "idempotence_counterexamples": idem_violations,
            "idempotence_clean": sum(1 for item in idempotence if item["status"] == "observed_within_bounds"),
            "commutativity_counterexamples": comm_violations,
            "dead_state_functions": dead_state_fns,
            "historical_regressions": len(regressions),
            "contract_violations": len(contract_violations),
            "trojan_source_findings": len(trojan_source),
            "redos_findings": len(redos_findings),
            "exportable_test_files": len(exported_tests),
        },
        "scorecard": {
            "total_witnesses": len(boundaries) + len(stateful) + len(composed),
            "total_invariant_violations": idem_violations + comm_violations + dead_state_fns,
            "languages_verified": languages_verified,
            "zero_execution_guarantee": True,
            "health_score": health["score"],
            "health_grade": health["grade"],
            "health_deductions": health["deductions"],
        },
        "boundary_witnesses": boundaries,
        "stateful_witnesses": stateful,
        "composed_witnesses": composed,
        "idempotence_findings": idempotence,
        "commutativity_findings": commutativity,
        "reachability_findings": reachability,
        "historical_regressions": regressions,
        "contract_violations": contract_violations,
        "trojan_source_findings": trojan_source,
        "redos_findings": redos_findings,
        "exported_tests": exported_tests,
    }
    if diff_scope is not None:
        payload["diff_scope"] = diff_scope
    payload["audit_sha256"] = _seal(payload)
    payload["telemetry"] = {"elapsed_ms": elapsed_ms, "analysis_cache": cache_stats()}
    return payload


POLICY_GATE_KEYS = {
    "regressions": ("historical_regressions",),
    "idempotence": ("idempotence_counterexamples",),
    "commutativity": ("commutativity_counterexamples",),
    "dead_states": ("dead_state_functions",),
    "contracts": ("contract_violations",),
    "trojan_source": ("trojan_source_findings",),
    "redos": ("redos_findings",),
    "invariants": ("idempotence_counterexamples", "commutativity_counterexamples", "dead_state_functions"),
    "all": ("historical_regressions", "idempotence_counterexamples", "commutativity_counterexamples", "dead_state_functions", "contract_violations", "trojan_source_findings", "redos_findings"),
}


def evaluate_policy_gate(report: dict, fail_on: tuple[str, ...] | list[str]) -> dict:
    """Evaluate CI policy gate rules against an audit report summary."""
    summary = report.get("summary", {})
    triggered = {}
    for rule in fail_on:
        key = rule.strip().lower()
        if not key:
            continue
        if key not in POLICY_GATE_KEYS:
            raise ValueError(f"Unsupported --fail-on policy: {rule}")
        for metric in POLICY_GATE_KEYS[key]:
            count = int(summary.get(metric, 0))
            if count > 0:
                triggered[metric] = count
    return {"passed": not triggered, "triggered": triggered}


def render_audit_html(report: dict) -> str:
    """Render a zero-network, interactive HTML behavioral audit dashboard."""
    esc = html.escape
    summary = report.get("summary", {})
    invariant_total = int(report.get("scorecard", {}).get(
        "total_invariant_violations",
        summary.get("idempotence_counterexamples", 0)
        + summary.get("commutativity_counterexamples", 0)
        + summary.get("dead_state_functions", 0),
    ))
    raw_repo = str(report.get("repo", "unknown"))
    repo = esc(raw_repo)
    safe_file_prefix = re.sub(r"[^A-Za-z0-9._-]+", "-", raw_repo).strip("-") or "forkpoint"
    rev = esc(str(report.get("revision", ""))[:12])
    full_sha = str(report.get("audit_sha256", ""))
    sha = esc(full_sha[:16])
    langs = esc(", ".join(report.get("languages", [])) or "None")
    elapsed = esc(str(report.get("telemetry", {}).get("elapsed_ms", 0)))
    cache = report.get("telemetry", {}).get("analysis_cache", {})
    hit_rate = f"{round(float(cache.get('hit_rate', 0.0)) * 100, 1)}%"

    def _safe_json_embed(obj: dict) -> str:
        return json.dumps(obj, ensure_ascii=True, allow_nan=False).replace("</", "<\\/")

    def _safe_text_embed(text: str) -> str:
        return re.sub(r"</script", "<\\/script", text, flags=re.IGNORECASE)

    report_json_embed = _safe_json_embed(report)
    sarif_json_embed = _safe_json_embed(render_audit_sarif(report))
    intoto_json_embed = _safe_json_embed(to_intoto_statement(report))
    markdown_embed = _safe_text_embed(render_pr_markdown(report))
    mermaid_embed = _safe_text_embed(render_mermaid_diagrams(report))
    csv_embed = _safe_text_embed(render_findings_csv(report))

    def _trace_svg(initial, events, ref_trace, alt_trace=None, alt_label="Rival"):
        nodes = [(repr(initial), False, "", "", "Initial state")]
        for i, ev in enumerate(events):
            ref_val = ref_trace[i] if i < len(ref_trace) else "?"
            div = alt_trace is not None and i < len(alt_trace) and alt_trace[i] != ref_val
            alt_txt = f"{alt_label}: {repr(alt_trace[i])}" if div else ""
            detail = (
                f"Step {i + 1}: event {repr(ev)} -> {repr(ref_val)}"
                + (f" (diverges vs {alt_label} {repr(alt_trace[i])})" if div else "")
            )
            nodes.append((repr(ref_val), div, repr(ev), alt_txt, detail))
        widths = [max(96, min(164, len(lbl) * 8 + 26)) for lbl, _, _, _, _ in nodes]
        gap = 64
        xs = []
        cursor = 14
        for w_box in widths:
            xs.append(cursor)
            cursor += w_box + gap
        total_w = max(320, cursor - gap + 14)
        h = 108
        parts = [
            '<div class="trace-block">',
            f'<div class="trace-wrap"><svg class="trace-svg" viewBox="0 0 {total_w} {h}" '
            f'width="{total_w}" height="{h}" preserveAspectRatio="xMinYMid meet" '
            f'role="img" aria-label="Interactive state transition diagram">',
        ]
        cy = 48
        for i, (label, div, ev, alt_txt, detail) in enumerate(nodes):
            x, w_box = xs[i], widths[i]
            cx = x + w_box / 2
            if i > 0:
                x1 = xs[i - 1] + widths[i - 1] + 4
                x2 = x - 4
                parts.append(
                    f'<line class="flow-line" x1="{x1}" y1="{cy}" x2="{x2}" y2="{cy}" />'
                    f'<text class="edge-lbl" x="{(x1 + x2) / 2}" y="{cy - 10}" text-anchor="middle">{esc(ev[:14])}</text>'
                )
            node_cls = "node-box diverge" if div else ("node-box init" if i == 0 else "node-box")
            parts.append(
                f'<g class="trace-node" tabindex="0" role="button" data-step="{i}" '
                f'data-detail="{esc(detail)}" onclick="focusTraceNode(this)" '
                f'onkeydown="if(event.key===\'Enter\'||event.key===\' \'){{event.preventDefault();focusTraceNode(this);}}">'
                f'<rect class="{node_cls}" x="{x}" y="{cy - 18}" width="{w_box}" height="36" rx="10" />'
                f'<text class="node-lbl" x="{cx}" y="{cy + 4}" text-anchor="middle">{esc(label[:18])}</text>'
            )
            if alt_txt:
                parts.append(f'<text class="div-lbl" x="{cx}" y="{cy + 36}" text-anchor="middle">{esc(alt_txt[:22])}</text>')
            parts.append("</g>")
        parts.append('</svg></div><div class="trace-detail muted">Click any state node to inspect transition step</div></div>')
        return "".join(parts)

    def _trace_html(initial, events, ref_trace, alt_trace=None, alt_label="Rival"):
        return _trace_svg(initial, events, ref_trace, alt_trace, alt_label)

    cards_html = []
    file_counts = Counter()
    file_kind_counts = Counter()
    lang_counts = Counter()
    kind_counts = Counter()
    idx = 0

    def _add_card(kind: str, path: str, language: str, search_text: str, tag_cls: str, tag_label: str,
                  title_html: str, body_html: str, raw_obj: dict, score_cat: str = "witness"):
        nonlocal idx
        idx += 1
        norm_path = str(path or "unknown")
        norm_lang = str(language or "Python")
        file_counts[norm_path] += 1
        file_kind_counts[(norm_path, kind)] += 1
        lang_counts[norm_lang] += 1
        kind_counts[kind] += 1
        raw_attr = esc(json.dumps(raw_obj, ensure_ascii=True, allow_nan=False))
        finding_key = hashlib.sha256(
            f"{kind}:{norm_path}:{title_html}:{raw_attr[:120]}".encode("utf-8")
        ).hexdigest()[:14]
        sim_btn = (
            f'<button class="mini-btn sim-btn" type="button" data-copy="{raw_attr}" onclick="openSimulator(this)">Simulate</button>'
            if kind == "boundary" else ""
        )
        cards_html.append(
            f'<article class="card" style="--i:{idx}" data-id="{finding_key}" '
            f'data-kind="{kind}" data-score-cat="{score_cat}" data-path="{esc(norm_path)}" data-lang="{esc(norm_lang)}" '
            f'data-triage="open" data-text="{esc((search_text + " " + norm_path + " " + norm_lang).lower())}">'
            f'<div class="card-top">'
            f'<span class="tag {tag_cls}">{tag_label}</span>'
            f'<div class="card-actions">'
            f'<select class="triage-select" aria-label="Finding triage status" onchange="setCardTriage(this)">'
            f'<option value="open">Open</option>'
            f'<option value="reviewed">Reviewed</option>'
            f'<option value="flagged">Flagged</option>'
            f'<option value="muted">Muted</option>'
            f'</select>'
            f'{sim_btn}'
            f'<button class="mini-btn inspect-btn" type="button" data-copy="{raw_attr}" data-title="{esc(tag_label)}" onclick="openInspector(this)">Inspect</button>'
            f'<button class="mini-btn" type="button" data-copy="{raw_attr}" data-title="{esc(tag_label)}" onclick="copyFindingIssue(this)">Copy MD</button>'
            f'<button class="mini-btn" type="button" data-copy="{raw_attr}" onclick="copyFromAttr(this, \'Witness JSON copied\')">Copy</button>'
            f'</div>'
            f'</div>'
            f'<h3>{title_html}</h3>'
            f'{body_html}'
            f'<div class="card-note-wrap"><input class="card-note" type="text" placeholder="Add reviewer note..." aria-label="Reviewer note" oninput="setCardNote(this)"></div>'
            f'</article>'
        )

    for sw in report.get("stateful_witnesses", []):
        _add_card(
            "stateful", sw["path"], "Python",
            f"{sw['path']} {sw['function']} {sw['hypothesis']}", "stateful", "Stateful Witness",
            f'{esc(sw["function"])} <span class="muted">in {esc(sw["path"])}</span>',
            f'<p class="muted">Distinguishes <code>{esc(sw["hypothesis"])}</code></p>'
            f'{_trace_html(sw["initial"], sw["events"], sw["reference_trace"], sw["alternative_trace"])}',
            sw,
        )
    for reg in report.get("historical_regressions", []):
        _add_card(
            "regression", reg["path"], "Python",
            f"{reg['path']} {reg['function']}", "regression", "Commit Regression",
            f'{esc(reg["function"])} <span class="muted">in {esc(reg["path"])}</span>',
            f'<p class="muted">Commit diff: <code>{esc(reg["previous_revision"][:8])}</code> &rarr; <code>{esc(reg["current_revision"][:8])}</code></p>'
            f'{_trace_html(reg["initial"], reg["events"], reg["current_trace"], reg["previous_trace"], "Prev")}',
            reg, score_cat="regression",
        )
    for cw in report.get("composed_witnesses", []):
        guard = cw.get("changed_guard") or {}
        _add_card(
            "composed", cw["path"], "Python",
            f"{cw['path']} {cw['function']}", "composed", "Cross-Function Composition",
            f'{esc(cw["function"])}({esc(repr(cw["argument"]))}) <span class="muted">in {esc(cw["path"])}</span>',
            f'<p>Expected: <code>{esc(repr(cw["expected"]))}</code> &middot; Rival: <code>{esc(repr(cw["alternative"]))}</code> '
            f'via guard <code>{esc(str(guard.get("original", "")))}</code> &rarr; <code>{esc(str(guard.get("replacement", "")))}</code> '
            f'at <code>{esc(str(guard.get("path", "")))}:{esc(str(guard.get("line", "")))}</code></p>',
            cw,
        )
    for idem in report.get("idempotence_findings", []):
        if idem["status"] == "counterexample":
            _add_card(
                "invariant", idem["path"], "Python",
                f"{idem['path']} {idem['function']} idempotence", "warn", "Idempotence Counterexample",
                f'{esc(idem["function"])} <span class="muted">in {esc(idem["path"])}</span>',
                f'<p>Events: <code>{esc(repr(idem["events"]))}</code> &rarr; Trace: <code>{esc(repr(idem["trace"]))}</code></p>',
                idem, score_cat="idempotence",
            )
    for cf in report.get("commutativity_findings", []):
        if cf["status"] == "counterexample":
            _add_card(
                "invariant", cf["path"], "Python",
                f"{cf['path']} {cf['function']} commutativity", "warn", "Order-Dependence (Commutativity)",
                f'{esc(cf["function"])} <span class="muted">in {esc(cf["path"])}</span>',
                f'<p><code>{esc(repr(cf["order_ab"]))}</code> &rarr; <code>{esc(repr(cf["trace_ab"][-1]))}</code> '
                f'vs <code>{esc(repr(cf["order_ba"]))}</code> &rarr; <code>{esc(repr(cf["trace_ba"][-1]))}</code></p>',
                cf, score_cat="commutativity",
            )
    for rf in report.get("reachability_findings", []):
        if rf["status"] == "dead_states_detected":
            _add_card(
                "invariant", rf["path"], "Python",
                f"{rf['path']} {rf['function']} dead state unreachable", "regression", "Dead State Detected",
                f'{esc(rf["function"])} <span class="muted">in {esc(rf["path"])}</span>',
                f'<p>Unreachable declared states: <code>{esc(repr(rf["unreachable_declared_states"]))}</code> '
                f'(reachable: <code>{esc(repr(rf["reachable_states"]))}</code>)</p>',
                rf, score_cat="dead_state",
            )
    for cv in report.get("contract_violations", []):
        _add_card(
            "regression", str(cv.get("path", "")), "Contract",
            f"{cv.get('path', '')} {cv.get('function', '')} {cv.get('rule_id', '')} contract", "regression",
            "Contract Violation",
            f'{esc(str(cv.get("rule_id", "")))} <span class="muted">in {esc(str(cv.get("path", "")))}</span>',
            f'<p>{esc(str(cv.get("reason", "")))}</p>',
            cv, score_cat="contract",
        )
    for ts in report.get("trojan_source_findings", []):
        _add_card(
            "regression", str(ts.get("path", "")), "Unicode",
            f"{ts.get('path', '')} {ts.get('kind', '')} {ts.get('cve', '')} trojan source unicode bidi homoglyph",
            "regression", f'Trojan Source ({esc(str(ts.get("cve", "Unicode")))})',
            f'{esc(str(ts.get("kind", "unicode")))} <span class="muted">at {esc(str(ts.get("path", "")))}:{ts.get("line", 0)}</span>',
            f'<p>Escaped preview: <code>{esc(str(ts.get("escaped_line", "")))}</code></p>',
            ts, score_cat="contract",
        )
    for rd in report.get("redos_findings", []):
        _add_card(
            "regression", str(rd.get("path", "")), str(rd.get("language", "Regex")),
            f"{rd.get('path', '')} {rd.get('kind', '')} {rd.get('pattern', '')} redos regex backtracking",
            "warn", f'ReDoS ({esc(str(rd.get("kind", "regex")))})',
            f'{esc(str(rd.get("call", "regex")))} <span class="muted">at {esc(str(rd.get("path", "")))}:{rd.get("line", 0)}</span>',
            f'<p>Pattern <code>{esc(str(rd.get("pattern", "")))}</code>: {esc(str(rd.get("reason", "")))}</p>',
            rd, score_cat="contract",
        )
    for bw in report.get("boundary_witnesses", []):
        _add_card(
            "boundary", bw["path"], bw["language"],
            f"{bw['path']} {bw['function']} {bw['language']}", "boundary",
            f'{esc(bw["language"])} Boundary',
            f'{esc(bw["function"] or bw["parameter"])} <span class="muted">at {esc(bw["path"])}:{bw["line"]}</span>',
            f'<p>Guard <code>{esc(bw["parameter"])} {esc(bw["comparison"])} {bw["argument"]}</code>: '
            f'expected <code>{esc(repr(bw["expected"]))}</code> vs rival <code>{esc(repr(bw["alternative"]))}</code></p>',
            bw,
        )

    tests_html = []
    for path, code in report.get("exported_tests", {}).items():
        code_attr = esc(code)
        tests_html.append(
            f'<details class="test-box">'
            f'<summary><span>Regression tests for <code>{esc(path)}</code></span>'
            f'<button class="mini-btn" type="button" data-copy="{code_attr}" onclick="event.preventDefault();copyFromAttr(this, \'Test code copied\')">Copy Test</button>'
            f'</summary>'
            f'<pre><code>{esc(code)}</code></pre>'
            f'</details>'
        )

    # F4: Collapsible File Tree Sidebar HTML
    dir_groups: dict[str, list[tuple[str, int]]] = {}
    for fpath, cnt in sorted(file_counts.items(), key=lambda item: (-item[1], item[0])):
        parent = os.path.dirname(fpath) or "(root)"
        dir_groups.setdefault(parent, []).append((fpath, cnt))
    tree_parts = [
        f'<button class="tree-item active" type="button" data-file="" onclick="setFile(\'\', this)">'
        f'<span class="tree-name">All Files</span><span class="tree-cnt">{len(cards_html)}</span></button>'
    ]
    for parent, items in sorted(dir_groups.items()):
        dir_total = sum(c for _, c in items)
        tree_parts.append(
            f'<details class="tree-dir" open><summary><span>{esc(parent)}</span>'
            f'<span class="tree-cnt">{dir_total}</span></summary>'
        )
        for fpath, cnt in items:
            base = os.path.basename(fpath) or fpath
            tree_parts.append(
                f'<button class="tree-item" type="button" data-file="{esc(fpath)}" title="{esc(fpath)}" '
                f'onclick="setFile(this.dataset.file, this)">'
                f'<span class="tree-name">{esc(base)}</span><span class="tree-cnt">{cnt}</span></button>'
            )
        tree_parts.append("</details>")
    file_tree_html = "".join(tree_parts)

    # F5: Clickable SVG Distribution Charts (Languages + Categories)
    palette = ["#d4af37", "#00b4ff", "#00d68f", "#7c4dff", "#ff3b82", "#f59e0b", "#64748b"]

    def _bar_chart_svg(items: list[tuple[str, int]], filter_type: str, title: str) -> str:
        if not items:
            return f'<div class="chart-card"><div class="chart-title">{esc(title)}</div><p class="muted">No data</p></div>'
        max_val = max(v for _, v in items) or 1
        row_h = 26
        svg_h = max(44, len(items) * row_h + 12)
        rows = []
        for i, (label, val) in enumerate(items[:8]):
            y = 6 + i * row_h
            bar_w = max(8, int((val / max_val) * 210))
            col = palette[i % len(palette)]
            rows.append(
                f'<g class="chart-bar" tabindex="0" role="button" data-filter-type="{filter_type}" '
                f'data-filter-val="{esc(label)}" onclick="applyChartFilter(this)" '
                f'onkeydown="if(event.key===\'Enter\'||event.key===\' \'){{event.preventDefault();applyChartFilter(this);}}">'
                f'<text class="chart-lbl" x="0" y="{y + 15}">{esc(label[:16])}</text>'
                f'<rect x="116" y="{y + 3}" width="210" height="14" rx="7" class="chart-track"/>'
                f'<rect x="116" y="{y + 3}" width="{bar_w}" height="14" rx="7" fill="{col}"/>'
                f'<text class="chart-val" x="334" y="{y + 15}">{val}</text>'
                f'</g>'
            )
        return (
            f'<div class="chart-card"><div class="chart-title">{esc(title)} '
            f'<span class="muted">(click bar to filter)</span></div>'
            f'<svg viewBox="0 0 368 {svg_h}" width="100%" height="{svg_h}" role="img" aria-label="{esc(title)}">'
            f'{"".join(rows)}</svg></div>'
        )

    lang_chart = _bar_chart_svg(lang_counts.most_common(), "lang", "Findings by Language")
    cat_chart = _bar_chart_svg(kind_counts.most_common(), "kind", "Findings by Category")

    # F23: File x Category Risk Hotspot Matrix
    hotspot_kinds = ("regression", "invariant", "stateful", "composed", "boundary")
    ranked_files = sorted(
        file_counts.keys(),
        key=lambda fp: (
            -(file_kind_counts[(fp, "regression")] * 3 + file_kind_counts[(fp, "invariant")] * 2 + file_counts[fp]),
            fp,
        ),
    )[:8]
    hm_rows = []
    for fp in ranked_files:
        cells = []
        for hk in hotspot_kinds:
            cnt = file_kind_counts[(fp, hk)]
            heat = "heat-0" if cnt == 0 else ("heat-high" if hk in ("regression", "invariant") else "heat-med")
            cells.append(
                f'<td><button class="hm-cell {heat}" type="button" data-file="{esc(fp)}" data-kind="{hk}" '
                f'onclick="applyHotspotCell(this.dataset.file, this.dataset.kind)">{cnt}</button></td>'
            )
        hm_rows.append(
            f'<tr><th scope="row"><button class="hm-file" type="button" data-file="{esc(fp)}" '
            f'onclick="applyHotspotCell(this.dataset.file, \'all\')">{esc(fp)}</button></th>'
            f'{chr(10).join(cells)}</tr>'
        )
    hotspot_html = (
        '<section class="chart-card hotspot-card" id="hotspot-matrix">'
        '<div class="chart-title">File &times; Category Risk Hotspot Matrix '
        '<span class="muted">(click any cell or file to filter)</span></div>'
        '<div class="hm-wrap"><table class="hm-table"><thead><tr>'
        '<th>File</th><th>Regressions</th><th>Invariants</th><th>Stateful</th><th>Composed</th><th>Boundary</th>'
        '</tr></thead><tbody>' + "".join(hm_rows) + '</tbody></table></div></section>'
    ) if hm_rows else ""

    health = compute_health_score(report)
    health_score = int(health["score"])
    health_grade = esc(str(health["grade"]))
    health_color = "#10b981" if health_score >= 90 else ("#00b4ff" if health_score >= 75 else ("#f59e0b" if health_score >= 55 else "#f43f5e"))
    gauge_arc_len = 144.51
    gauge_offset = round(gauge_arc_len * (1.0 - max(0, min(100, health_score)) / 100.0), 2)
    total_cards = len(cards_html)
    storage_key = esc(f"forkpoint_triage_{full_sha[:16] or 'local'}")
    notes_storage_key = esc(f"forkpoint_notes_{full_sha[:16] or 'local'}")
    return f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'; script-src 'unsafe-inline'; base-uri 'none'">
<title>Forkpoint Behavioral Audit — {repo}</title>
<style>
:root {{
  --white: #ffffff;
  --pearl: #f7f8fc;
  --surface: #ffffff;
  --surface-alt: #f4f6fb;
  --silver-100: #eef1f7;
  --silver-200: #dce2ee;
  --silver-400: #9aa5ba;
  --silver-600: #5a657d;
  --ink: #111827;
  --gold: #d4af37;
  --gold-deep: #a67c00;
  --gold-soft: #fff8e1;
  --rgb: linear-gradient(90deg, #ff3b82, #ffae00, #00d68f, #00b4ff, #7c4dff, #ff3b82);
  --shadow: 0 10px 30px rgba(17, 24, 39, 0.06);
  --shadow-hover: 0 18px 42px rgba(212, 175, 55, 0.16), 0 6px 18px rgba(17, 24, 39, 0.08);
}}
html[data-theme="dark"] {{
  --white: #0f172a;
  --pearl: #070b14;
  --surface: #0f172a;
  --surface-alt: #162033;
  --silver-100: #1e293b;
  --silver-200: #2a364d;
  --silver-400: #64748b;
  --silver-600: #94a3b8;
  --ink: #f1f5f9;
  --gold: #e2be4a;
  --gold-deep: #f8e396;
  --gold-soft: rgba(212, 175, 55, 0.14);
  --shadow: 0 12px 32px rgba(0, 0, 0, 0.35);
  --shadow-hover: 0 18px 42px rgba(212, 175, 55, 0.2), 0 6px 20px rgba(0, 0, 0, 0.45);
}}
* {{ box-sizing: border-box; }}
@keyframes rgbFlow {{ 0% {{ background-position: 0% 50%; }} 100% {{ background-position: 200% 50%; }} }}
@keyframes goldShimmer {{ 0% {{ background-position: -200% 0; }} 100% {{ background-position: 200% 0; }} }}
@keyframes fadeSlideUp {{ from {{ opacity: 0; transform: translateY(14px); }} to {{ opacity: 1; transform: translateY(0); }} }}
@keyframes toastIn {{ from {{ opacity: 0; transform: translate(-50%, 14px); }} to {{ opacity: 1; transform: translate(-50%, 0); }} }}
@keyframes dashFlow {{ to {{ stroke-dashoffset: -24; }} }}
@keyframes floatOrb {{ 0%, 100% {{ transform: translate3d(0,0,0) scale(1); }} 50% {{ transform: translate3d(18px,-16px,0) scale(1.06); }} }}
@keyframes pulseRing {{ 0%, 100% {{ stroke-opacity: 1; }} 50% {{ stroke-opacity: 0.45; }} }}

body {{
  margin: 0;
  font-family: "SF Pro Text", -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, "Helvetica Neue", sans-serif;
  -webkit-font-smoothing: antialiased;
  -moz-osx-font-smoothing: grayscale;
  text-rendering: optimizeLegibility;
  font-feature-settings: "cv02", "cv03", "cv04", "cv11";
  background:
    radial-gradient(900px 420px at 8% -4%, rgba(212, 175, 55, 0.14), transparent 60%),
    radial-gradient(800px 420px at 92% 0%, rgba(192, 199, 212, 0.22), transparent 60%),
    var(--pearl);
  color: var(--ink);
  line-height: 1.6;
  min-height: 100vh;
}}
body.rgb-aura {{
  background:
    radial-gradient(640px 340px at 10% -5%, rgba(255, 59, 130, 0.10), transparent 60%),
    radial-gradient(640px 340px at 50% -8%, rgba(212, 175, 55, 0.15), transparent 60%),
    radial-gradient(640px 340px at 92% -5%, rgba(0, 180, 255, 0.11), transparent 60%),
    var(--pearl);
}}
.rgb-bar {{
  height: 5px;
  width: 100%;
  background: var(--rgb);
  background-size: 200% 100%;
  animation: rgbFlow 5s linear infinite;
}}
.wrap {{ max-width: 1320px; margin: 0 auto; padding: 26px 20px 72px; }}

.hero {{
  position: relative;
  background: linear-gradient(135deg, var(--surface) 0%, var(--surface-alt) 100%);
  border: 1px solid var(--silver-200);
  border-radius: 20px;
  padding: 24px 26px;
  box-shadow: var(--shadow);
  overflow: hidden;
  animation: fadeSlideUp 0.45s ease both;
}}
.hero::after {{
  content: "";
  position: absolute;
  inset: 0;
  border-radius: 20px;
  padding: 1.5px;
  background: linear-gradient(120deg, rgba(212,175,55,0.65), rgba(192,199,212,0.45), rgba(0,180,255,0.45), rgba(255,59,130,0.45));
  -webkit-mask: linear-gradient(#fff 0 0) content-box, linear-gradient(#fff 0 0);
  -webkit-mask-composite: xor;
  mask-composite: exclude;
  pointer-events: none;
}}
.hero-top {{ display: flex; justify-content: space-between; align-items: flex-start; gap: 16px; flex-wrap: wrap; }}
.eyebrow {{
  display: inline-flex; align-items: center; gap: 8px;
  font-size: 0.74rem; font-weight: 700; letter-spacing: 0.12em; text-transform: uppercase;
  color: var(--gold-deep);
  background: var(--gold-soft);
  border: 1px solid rgba(212, 175, 55, 0.45);
  padding: 4px 12px; border-radius: 999px; margin-bottom: 10px;
}}
h1, h2, h3 {{
  font-family: "SF Pro Display", "Avenir Next", -apple-system, BlinkMacSystemFont, "Segoe UI", sans-serif;
  letter-spacing: -0.022em;
}}
h1 {{
  margin: 0 0 8px;
  font-size: clamp(1.55rem, 2.8vw, 2.05rem);
  font-weight: 800;
  color: var(--ink);
}}
.meta {{ color: var(--silver-600); font-size: 0.87rem; display: flex; flex-wrap: wrap; gap: 8px 14px; }}
.meta span {{ display: inline-flex; align-items: center; gap: 5px; }}
.kbd {{
  display: inline-block; padding: 1px 6px; font-size: 0.72rem; font-weight: 700;
  border-radius: 6px; border: 1px solid var(--silver-200);
  background: var(--silver-100); color: var(--ink);
  font-family: ui-monospace, SFMono-Regular, Menlo, monospace;
}}
.seal {{
  background: var(--surface-alt);
  border: 1px solid rgba(212, 175, 55, 0.55);
  border-radius: 14px;
  padding: 10px 14px;
  text-align: right;
  box-shadow: 0 4px 14px rgba(212, 175, 55, 0.12);
}}
.seal .seal-title {{ font-size: 0.72rem; font-weight: 700; text-transform: uppercase; letter-spacing: 0.08em; color: var(--gold-deep); }}
.seal code {{ font-size: 0.85rem; background: transparent; border: 0; color: var(--ink); font-weight: 700; }}

.toolbar {{
  display: flex; flex-wrap: wrap; gap: 8px; margin-top: 16px; padding-top: 14px;
  border-top: 1px solid var(--silver-200);
}}
.btn {{
  appearance: none;
  border: 1px solid var(--silver-200);
  background: var(--surface);
  color: var(--ink);
  font-size: 0.82rem; font-weight: 650;
  padding: 8px 13px; border-radius: 10px;
  cursor: pointer;
  display: inline-flex; align-items: center; gap: 6px;
  transition: transform 0.16s ease, box-shadow 0.16s ease, border-color 0.16s ease;
  box-shadow: 0 2px 6px rgba(17, 24, 39, 0.05);
}}
.btn:hover {{
  transform: translateY(-2px);
  border-color: var(--gold);
  box-shadow: 0 8px 18px rgba(212, 175, 55, 0.2);
}}
.btn:active {{ transform: translateY(0); }}
.btn.gold {{
  background: linear-gradient(135deg, #f3d778 0%, #d4af37 55%, #b88908 100%);
  color: #1c1502; border-color: #b88908;
}}
.btn.rgb {{
  background: var(--surface);
  border: 1.5px solid transparent;
  background-image: linear-gradient(var(--surface), var(--surface)), var(--rgb);
  background-origin: border-box;
  background-clip: padding-box, border-box;
  background-size: 100% 100%, 200% 100%;
  animation: rgbFlow 4s linear infinite;
}}

.kpis {{
  display: grid; grid-template-columns: repeat(auto-fit, minmax(170px, 1fr));
  gap: 12px; margin: 18px 0 18px;
}}
.kpi {{
  background: linear-gradient(145deg, var(--surface) 0%, var(--surface-alt) 100%);
  border: 1px solid var(--silver-200);
  border-radius: 15px;
  padding: 14px 16px;
  box-shadow: var(--shadow);
  transition: transform 0.2s ease, box-shadow 0.2s ease, border-color 0.2s ease;
}}
.kpi:hover {{ transform: translateY(-3px); border-color: var(--gold); box-shadow: var(--shadow-hover); }}
.kpi .num {{
  font-size: 1.85rem; font-weight: 800; letter-spacing: -0.03em;
  background: linear-gradient(135deg, var(--ink) 0%, var(--gold) 100%);
  -webkit-background-clip: text; background-clip: text; color: transparent;
}}
.kpi .lbl {{ font-size: 0.8rem; font-weight: 600; color: var(--silver-600); margin-top: 2px; }}

.charts-row {{
  display: grid; grid-template-columns: repeat(auto-fit, minmax(300px, 1fr));
  gap: 14px; margin-bottom: 18px;
}}
.chart-card {{
  background: var(--surface);
  border: 1px solid var(--silver-200);
  border-radius: 15px;
  padding: 14px 16px;
  box-shadow: var(--shadow);
}}
.chart-title {{ font-size: 0.86rem; font-weight: 700; margin-bottom: 8px; color: var(--ink); }}
.chart-bar {{ cursor: pointer; transition: opacity 0.15s ease; }}
.chart-bar:hover {{ opacity: 0.82; }}
.chart-bar:focus-visible {{ outline: 2px solid var(--gold); }}
.chart-lbl {{ fill: var(--ink); font-size: 12px; font-weight: 600; }}
.chart-val {{ fill: var(--silver-600); font-size: 12px; font-weight: 700; font-variant-numeric: tabular-nums; }}
.chart-track {{ fill: var(--silver-100); }}

.workspace {{
  display: grid; grid-template-columns: 248px minmax(0, 1fr); gap: 18px; align-items: start;
}}
.workspace.sidebar-collapsed {{ grid-template-columns: minmax(0, 1fr); }}
.workspace.sidebar-collapsed .file-tree {{ display: none; }}
.file-tree {{
  position: sticky; top: 16px; max-height: calc(100vh - 36px); overflow: auto;
  background: var(--surface); border: 1px solid var(--silver-200);
  border-radius: 15px; padding: 12px; box-shadow: var(--shadow);
}}
.tree-head {{
  display: flex; justify-content: space-between; align-items: center;
  font-size: 0.78rem; font-weight: 750; text-transform: uppercase; letter-spacing: 0.08em;
  color: var(--gold-deep); margin-bottom: 8px; padding-bottom: 6px; border-bottom: 1px solid var(--silver-200);
}}
.tree-dir {{ margin-top: 6px; }}
.tree-dir summary {{
  display: flex; justify-content: space-between; align-items: center;
  cursor: pointer; font-size: 0.76rem; font-weight: 700; color: var(--silver-600);
  padding: 4px 6px; list-style: none;
}}
.tree-item {{
  appearance: none; width: 100%; border: 1px solid transparent; background: transparent;
  color: var(--ink); display: flex; justify-content: space-between; align-items: center; gap: 6px;
  padding: 6px 8px; border-radius: 8px; cursor: pointer; font-size: 0.8rem; text-align: left;
  transition: background 0.14s ease, border-color 0.14s ease;
}}
.tree-item:hover {{ background: var(--silver-100); border-color: var(--silver-200); }}
.tree-item.active {{ background: var(--gold-soft); border-color: var(--gold); color: var(--gold-deep); font-weight: 700; }}
.tree-name {{ overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }}
.tree-cnt {{
  font-size: 0.72rem; font-weight: 700; padding: 1px 6px; border-radius: 999px;
  background: var(--silver-100); color: var(--silver-600); flex-shrink: 0;
}}
.tree-item.active .tree-cnt {{ background: var(--gold); color: #1c1502; }}

.filter-bar {{
  display: flex; flex-wrap: wrap; gap: 10px; align-items: center; justify-content: space-between;
  margin-bottom: 12px;
}}
.pill-tabs, .triage-tabs {{ display: flex; flex-wrap: wrap; gap: 6px; align-items: center; }}
.pill-tab {{
  appearance: none;
  border: 1px solid var(--silver-200);
  background: var(--surface);
  color: var(--silver-600);
  font-size: 0.78rem; font-weight: 650;
  padding: 6px 11px; border-radius: 999px;
  cursor: pointer;
  transition: all 0.16s ease;
}}
.pill-tab:hover {{ border-color: var(--gold); color: var(--ink); }}
.pill-tab.active {{
  background: linear-gradient(135deg, #111827 0%, #2a3347 100%);
  color: #f8e396;
  border-color: var(--gold);
}}
.search {{
  flex: 1 1 220px; max-width: 320px;
  background: var(--surface); color: var(--ink);
  border: 1px solid var(--silver-200);
  border-radius: 999px; padding: 7px 14px; font-size: 0.85rem;
  outline: none; transition: border-color 0.2s, box-shadow 0.2s;
}}
.search:focus {{ border-color: var(--gold); box-shadow: 0 0 0 3px rgba(212, 175, 55, 0.22); }}
.active-filters {{
  display: flex; flex-wrap: wrap; gap: 8px; align-items: center;
  margin-bottom: 12px; font-size: 0.8rem; color: var(--silver-600);
}}

.grid {{ display: grid; grid-template-columns: repeat(auto-fill, minmax(310px, 1fr)); gap: 14px; }}
.card {{
  background: linear-gradient(160deg, var(--surface) 0%, var(--surface-alt) 100%);
  border: 1px solid var(--silver-200);
  border-radius: 15px;
  padding: 16px;
  box-shadow: var(--shadow);
  transition: transform 0.2s ease, box-shadow 0.2s ease, border-color 0.2s ease, opacity 0.2s ease;
  animation: fadeSlideUp 0.4s ease both;
  animation-delay: calc(min(var(--i, 1), 10) * 35ms);
}}
.card:hover {{ transform: translateY(-3px); border-color: var(--gold); box-shadow: var(--shadow-hover); }}
.card[data-triage="reviewed"] {{ border-left: 4px solid #10b981; }}
.card[data-triage="flagged"] {{ border-left: 4px solid #f43f5e; }}
.card[data-triage="muted"] {{ opacity: 0.62; border-left: 4px solid var(--silver-400); }}
.card-top {{ display: flex; justify-content: space-between; align-items: center; gap: 6px; flex-wrap: wrap; margin-bottom: 8px; }}
.card h3 {{ margin: 4px 0 8px; font-size: 1rem; color: var(--ink); overflow-wrap: anywhere; }}
.card p {{ margin: 6px 0; font-size: 0.88rem; overflow-wrap: anywhere; }}
.muted {{ color: var(--silver-600); font-weight: 450; font-size: 0.82rem; }}
.card-actions {{ display: inline-flex; gap: 5px; align-items: center; flex-wrap: wrap; }}

.triage-select {{
  border: 1px solid var(--silver-200); background: var(--surface); color: var(--ink);
  font-size: 0.72rem; font-weight: 650; border-radius: 7px; padding: 3px 6px; cursor: pointer;
}}
.mini-btn {{
  appearance: none;
  border: 1px solid var(--silver-200);
  background: var(--silver-100);
  color: var(--ink);
  font-size: 0.72rem; font-weight: 650;
  padding: 4px 9px; border-radius: 7px;
  cursor: pointer; transition: all 0.14s ease;
}}
.mini-btn:hover {{ border-color: var(--gold); background: var(--gold-soft); }}
.inspect-btn {{ border-color: rgba(212,175,55,0.6); color: var(--gold-deep); }}

.tag {{
  display: inline-block; font-size: 0.7rem; font-weight: 750;
  padding: 3px 9px; border-radius: 999px;
  text-transform: uppercase; letter-spacing: 0.05em;
  border: 1px solid transparent;
}}
.tag.stateful {{ background: #edf5ff; color: #0066cc; border-color: #b8d8ff; }}
.tag.boundary {{ background: #ecfdf5; color: #047857; border-color: #a7f3d0; }}
.tag.composed {{ background: #f5f0ff; color: #6d28d9; border-color: #ddd6fe; }}
.tag.regression {{ background: #fff1f4; color: #be123c; border-color: #fecdd3; }}
.tag.warn {{ background: #fffbeb; color: #b45309; border-color: #fde68a; }}

code {{
  font-family: "SF Mono", ui-monospace, "JetBrains Mono", Menlo, Monaco, Consolas, monospace;
  font-size: 0.85em; background: var(--silver-100); color: var(--ink);
  padding: 2px 5px; border-radius: 5px; border: 1px solid var(--silver-200);
}}

.section-head {{
  display: flex; justify-content: space-between; align-items: center; flex-wrap: wrap; gap: 10px;
  margin: 30px 0 10px;
}}
.section-head h2 {{ margin: 0; font-size: 1.16rem; }}
.test-box {{
  background: var(--surface); border: 1px solid var(--silver-200);
  border-radius: 14px; padding: 12px 16px; margin-top: 10px; box-shadow: var(--shadow);
}}
.test-box summary {{
  display: flex; justify-content: space-between; align-items: center; gap: 10px;
  cursor: pointer; font-weight: 650; list-style: none;
}}
pre {{
  overflow: auto; background: var(--surface-alt); color: var(--ink);
  border: 1px solid var(--silver-200); padding: 14px; border-radius: 10px;
  font-size: 0.81rem; margin: 12px 0 2px;
}}
pre code {{ background: transparent; border: 0; padding: 0; }}
.toast {{
  position: fixed; left: 50%; bottom: 24px; transform: translateX(-50%);
  background: linear-gradient(135deg, #111827, #273248);
  color: #f8e396; border: 1px solid var(--gold);
  padding: 10px 18px; border-radius: 999px; font-size: 0.84rem; font-weight: 650;
  box-shadow: 0 12px 30px rgba(17, 24, 39, 0.25);
  display: none; z-index: 150;
}}
.toast.show {{ display: block; animation: toastIn 0.2s ease both; }}
.orb {{ position: fixed; border-radius: 50%; filter: blur(60px); pointer-events: none; z-index: -1; opacity: 0.4; animation: floatOrb 11s ease-in-out infinite; }}
.orb.gold {{ width: 320px; height: 320px; top: -80px; left: -60px; background: radial-gradient(circle, rgba(212,175,55,0.45), transparent 70%); }}
.orb.silver {{ width: 340px; height: 340px; bottom: -90px; right: -70px; background: radial-gradient(circle, rgba(160,174,198,0.4), transparent 70%); animation-delay: -4s; }}
.orb.rgb {{ width: 260px; height: 260px; top: 38%; right: 6%; background: radial-gradient(circle, rgba(0,180,255,0.22), rgba(255,59,130,0.16), transparent 72%); animation-delay: -7s; }}
.trace-wrap {{ overflow-x: auto; padding-bottom: 4px; margin-top: 8px; }}
.trace-svg {{ display: block; overflow: visible; }}
.flow-line {{ stroke: var(--gold); stroke-width: 2.2; stroke-dasharray: 6 6; animation: dashFlow 1.2s linear infinite; }}
.edge-lbl {{ fill: var(--gold-deep); font-size: 11px; font-weight: 700; font-family: ui-monospace, Menlo, monospace; }}
.trace-node {{ cursor: pointer; transition: opacity 0.16s ease; }}
.trace-node.dimmed {{ opacity: 0.35; }}
.trace-node.focused .node-box {{ stroke: #00b4ff; stroke-width: 3; }}
.node-box {{ fill: var(--silver-100); stroke: var(--silver-400); stroke-width: 1.5; }}
.node-box.init {{ fill: var(--gold-soft); stroke: var(--gold); stroke-width: 2; }}
.node-box.diverge {{ fill: rgba(244,63,94,0.14); stroke: #f43f5e; stroke-width: 2.2; animation: pulseRing 1.8s ease-in-out infinite; }}
.node-lbl {{ fill: var(--ink); font-size: 12px; font-weight: 700; font-family: ui-monospace, Menlo, monospace; }}
.div-lbl {{ fill: #f43f5e; font-size: 10.5px; font-weight: 700; font-family: ui-monospace, Menlo, monospace; }}
.trace-detail {{
  margin-top: 4px; padding: 5px 8px; border-radius: 7px;
  background: var(--silver-100); font-family: ui-monospace, Menlo, monospace; font-size: 0.74rem;
}}
.modal-backdrop {{
  position: fixed; inset: 0; background: rgba(7,11,20,0.55); backdrop-filter: blur(6px);
  display: none; align-items: center; justify-content: center; padding: 20px; z-index: 120;
}}
.modal-backdrop.open {{ display: flex; animation: fadeSlideUp 0.18s ease both; }}
.modal {{
  width: 100%; max-width: 720px; max-height: 82vh; overflow: auto;
  background: var(--surface); border: 1.5px solid var(--gold);
  border-radius: 18px; padding: 20px; box-shadow: 0 24px 60px rgba(0,0,0,0.3);
}}
.modal-head {{
  display: flex; justify-content: space-between; align-items: center; gap: 12px;
  border-bottom: 1px solid var(--silver-200); padding-bottom: 10px; margin-bottom: 10px;
}}
.modal-head h3 {{ margin: 0; font-size: 1.08rem; }}
.cmdk-input {{
  width: 100%; padding: 10px 14px; border-radius: 10px; border: 1px solid var(--silver-200);
  background: var(--surface-alt); color: var(--ink); font-size: 0.92rem; margin-bottom: 10px; outline: none;
}}
.cmdk-input:focus {{ border-color: var(--gold); box-shadow: 0 0 0 3px rgba(212,175,55,0.2); }}
.cmdk-list {{ display: flex; flex-direction: column; gap: 6px; }}
.cmdk-item {{
  appearance: none; width: 100%; text-align: left;
  border: 1px solid var(--silver-200); background: var(--surface-alt); color: var(--ink);
  padding: 9px 12px; border-radius: 10px; cursor: pointer;
  display: flex; justify-content: space-between; align-items: center; font-size: 0.85rem; font-weight: 600;
}}
.cmdk-item:hover {{ border-color: var(--gold); background: var(--gold-soft); }}
.btn:focus-visible, .pill-tab:focus-visible, .mini-btn:focus-visible, .tree-item:focus-visible {{ outline: 2.5px solid var(--gold); outline-offset: 2px; }}
.health-badge {{
  display: inline-flex; align-items: center; gap: 6px; margin-top: 6px;
  padding: 4px 10px; border-radius: 999px; font-size: 0.78rem; font-weight: 800;
  border: 1.5px solid var(--gold); background: var(--gold-soft); color: var(--ink);
}}
.readiness-pill {{
  display: inline-flex; align-items: center; gap: 6px;
  padding: 4px 10px; border-radius: 999px; font-size: 0.76rem; font-weight: 700;
  background: var(--silver-100); border: 1px solid var(--silver-200); color: var(--ink);
}}
.diff-kpis {{ display: grid; grid-template-columns: repeat(4, minmax(0, 1fr)); gap: 8px; margin: 12px 0; }}
.diff-kpi {{ padding: 10px; border-radius: 10px; background: var(--surface-alt); border: 1px solid var(--silver-200); text-align: center; }}
.diff-kpi .v {{ font-size: 1.35rem; font-weight: 800; }}
.diff-kpi .k {{ font-size: 0.7rem; font-weight: 700; text-transform: uppercase; color: var(--silver-600); }}
.diff-kpi.new .v {{ color: #f43f5e; }}
.diff-kpi.resolved .v {{ color: #10b981; }}
.diff-list {{ max-height: 300px; overflow: auto; display: flex; flex-direction: column; gap: 6px; margin-top: 8px; }}
.diff-row {{ padding: 8px 10px; border-radius: 8px; background: var(--surface-alt); border: 1px solid var(--silver-200); font-size: 0.8rem; }}
.diff-row.new {{ border-left: 3.5px solid #f43f5e; }}
.diff-row.resolved {{ border-left: 3.5px solid #10b981; }}
.diff-file-input {{ width: 100%; padding: 10px; border: 1.5px dashed var(--silver-400); border-radius: 10px; background: var(--surface-alt); color: var(--ink); cursor: pointer; }}
.sim-btn {{ border-color: rgba(0, 180, 255, 0.55); color: #0077b6; }}
html[data-theme="dark"] .sim-btn {{ color: #38bdf8; }}
.sim-controls {{ display: flex; flex-wrap: wrap; align-items: center; gap: 10px; margin: 12px 0; padding: 12px; border-radius: 12px; background: var(--surface-alt); border: 1px solid var(--silver-200); }}
.sim-slider {{ flex: 1 1 200px; accent-color: var(--gold); cursor: pointer; }}
.sim-num {{ width: 92px; padding: 6px 10px; border-radius: 8px; border: 1px solid var(--silver-200); background: var(--surface); color: var(--ink); font-family: ui-monospace, Menlo, monospace; font-weight: 700; }}
.sim-grid {{ display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 12px; margin: 12px 0; }}
.sim-panel {{ padding: 12px 14px; border-radius: 12px; background: var(--surface-alt); border: 1.5px solid var(--silver-200); }}
.sim-panel.diverge {{ border-color: #f43f5e; background: rgba(244, 63, 94, 0.08); }}
.sim-panel.agree {{ border-color: #10b981; }}
.sim-panel h4 {{ margin: 0 0 6px; font-size: 0.78rem; text-transform: uppercase; letter-spacing: 0.06em; color: var(--silver-600); }}
.sim-outcome {{ font-size: 1.15rem; font-weight: 800; font-family: ui-monospace, Menlo, monospace; color: var(--ink); margin-top: 6px; }}
.sim-verdict {{ padding: 10px 14px; border-radius: 10px; font-weight: 750; font-size: 0.88rem; margin-top: 10px; }}
.sim-verdict.diverge {{ background: rgba(244, 63, 94, 0.14); border: 1.5px solid #f43f5e; color: #be123c; }}
html[data-theme="dark"] .sim-verdict.diverge {{ color: #fda4af; }}
.sim-verdict.agree {{ background: rgba(16, 185, 129, 0.14); border: 1.5px solid #10b981; color: #047857; }}
html[data-theme="dark"] .sim-verdict.agree {{ color: #6ee7b7; }}
.kbd-grid {{ display: grid; grid-template-columns: repeat(auto-fit, minmax(240px, 1fr)); gap: 8px; margin-top: 10px; }}
.kbd-row {{ display: flex; justify-content: space-between; align-items: center; padding: 8px 12px; border-radius: 10px; background: var(--surface-alt); border: 1px solid var(--silver-200); font-size: 0.84rem; }}
.health-gauge {{ display: block; margin: 6px auto 2px; }}
.gauge-track {{ fill: none; stroke: var(--silver-200); stroke-width: 10; stroke-linecap: round; }}
.gauge-arc {{ fill: none; stroke-width: 10; stroke-linecap: round; transition: stroke-dashoffset 0.6s ease; }}
.gauge-score {{ fill: var(--ink); font-size: 20px; font-weight: 850; font-family: "SF Pro Display", -apple-system, sans-serif; }}
.gauge-grade {{ fill: var(--silver-600); font-size: 10px; font-weight: 750; text-transform: uppercase; letter-spacing: 0.08em; }}
.card-note-wrap {{ margin-top: 10px; padding-top: 8px; border-top: 1px dashed var(--silver-200); }}
.card-note {{ width: 100%; border: 1px solid var(--silver-200); background: var(--surface); color: var(--ink); font-size: 0.78rem; padding: 5px 9px; border-radius: 8px; outline: none; }}
.card-note:focus {{ border-color: var(--gold); box-shadow: 0 0 0 2px rgba(212, 175, 55, 0.18); }}
.bulk-actions {{ display: inline-flex; flex-wrap: wrap; gap: 5px; align-items: center; margin-left: 4px; }}
.hotspot-card {{ margin-bottom: 18px; }}
.hm-wrap {{ overflow-x: auto; }}
.hm-table {{ width: 100%; border-collapse: collapse; font-size: 0.78rem; }}
.hm-table th, .hm-table td {{ padding: 5px 8px; border-bottom: 1px solid var(--silver-100); text-align: center; }}
.hm-table th:first-child {{ text-align: left; }}
.hm-file {{ appearance: none; border: 0; background: transparent; color: var(--ink); font-family: ui-monospace, Menlo, monospace; font-size: 0.76rem; font-weight: 650; cursor: pointer; text-align: left; padding: 2px 4px; border-radius: 5px; }}
.hm-file:hover {{ background: var(--gold-soft); color: var(--gold-deep); }}
.hm-cell {{ appearance: none; min-width: 34px; padding: 3px 8px; border-radius: 7px; border: 1px solid transparent; font-weight: 750; font-size: 0.76rem; cursor: pointer; }}
.hm-cell.heat-0 {{ background: var(--silver-100); color: var(--silver-400); }}
.hm-cell.heat-med {{ background: var(--gold-soft); color: var(--gold-deep); border-color: rgba(212,175,55,0.45); }}
.hm-cell.heat-high {{ background: rgba(244,63,94,0.14); color: #be123c; border-color: rgba(244,63,94,0.45); }}
html[data-theme="dark"] .hm-cell.heat-high {{ color: #fda4af; }}
.grid.compact-view {{ grid-template-columns: minmax(0, 1fr); gap: 8px; }}
.grid.compact-view .card {{ padding: 10px 14px; }}
.grid.compact-view .card p, .grid.compact-view .trace-block, .grid.compact-view .card-note-wrap {{ display: none; }}
.grid.compact-view .card h3 {{ margin: 2px 0 0; font-size: 0.92rem; }}
.card.card-focused {{ outline: 2.5px solid var(--gold); outline-offset: 2px; box-shadow: 0 0 0 5px rgba(212,175,55,0.18), var(--shadow-hover); }}
.policy-checks {{ display: grid; grid-template-columns: repeat(auto-fit, minmax(175px, 1fr)); gap: 8px; margin: 10px 0; }}
.policy-chk {{ display: flex; align-items: center; gap: 7px; padding: 8px 10px; border-radius: 10px; background: var(--surface-alt); border: 1px solid var(--silver-200); font-size: 0.8rem; font-weight: 650; cursor: pointer; }}
.policy-cli {{ font-family: ui-monospace, Menlo, monospace; font-size: 0.78rem; padding: 10px 12px; border-radius: 10px; background: var(--surface-alt); border: 1px solid var(--silver-200); overflow-x: auto; margin-top: 10px; white-space: pre-wrap; word-break: break-all; }}
@media (max-width: 900px) {{
  .workspace {{ grid-template-columns: minmax(0, 1fr); }}
  .file-tree {{ position: static; max-height: 280px; }}
}}
@media (prefers-reduced-motion: reduce) {{
  *, *::before, *::after {{ animation: none !important; transition: none !important; }}
}}
@media print {{
  .orb, .toolbar, .filter-bar, .triage-tabs, .card-actions, .toast, .modal-backdrop, .file-tree {{ display: none !important; }}
  .workspace {{ grid-template-columns: minmax(0, 1fr); }}
  body {{ background: #ffffff !important; color: #111827 !important; }}
  .hero, .kpi, .card, .test-box, .chart-card {{ box-shadow: none !important; break-inside: avoid; }}
}}
</style>
</head>
<body class="rgb-aura">
<div class="orb gold"></div><div class="orb silver"></div><div class="orb rgb"></div>
<div class="rgb-bar"></div>
<div class="wrap">
  <header class="hero">
    <div class="hero-top">
      <div>
        <div class="eyebrow">Forkpoint Zero-Execution Intelligence</div>
        <h1>Forkpoint Behavioral Audit: {repo}</h1>
        <div class="meta">
          <span>Commit: <code>{rev}</code></span>
          <span>Languages: <strong>{langs}</strong></span>
          <span>Files: <strong>{report.get("files_indexed", 0)}</strong></span>
          <span>Elapsed: <strong>{elapsed} ms</strong></span>
          <span>Cache Hit Rate: <strong>{hit_rate}</strong></span>
          <span>Shortcuts: <kbd class="kbd">&#8984;K</kbd> <kbd class="kbd">/</kbd> <kbd class="kbd">T</kbd> <kbd class="kbd">B</kbd> <kbd class="kbd">D</kbd> <kbd class="kbd">?</kbd></span>
        </div>
      </div>
      <div class="seal">
        <div class="seal-title">Verified Audit SHA-256</div>
        <code>{sha}&hellip;</code>
        <svg id="health-gauge" class="health-gauge" viewBox="0 0 120 78" width="120" height="78" role="img" aria-label="Behavioral Health Score {health_score} out of 100 Grade {health_grade}">
          <path class="gauge-track" d="M 14 68 A 46 46 0 0 1 106 68" />
          <path class="gauge-arc" d="M 14 68 A 46 46 0 0 1 106 68" stroke="{health_color}" stroke-dasharray="{gauge_arc_len}" stroke-dashoffset="{gauge_offset}" />
          <text class="gauge-score" x="60" y="56" text-anchor="middle">{health_score}</text>
          <text class="gauge-grade" x="60" y="71" text-anchor="middle">Grade {health_grade}</text>
        </svg>
        <div><span class="health-badge" id="verified-health" style="border-color:{health_color}">Health: {health_score}/100 ({health_grade})</span></div>
      </div>
    </div>
    <div class="toolbar">
      <button class="btn gold" type="button" onclick="downloadBlob('audit-json', '{safe_file_prefix}-forkpoint-audit.json', 'application/json')">Download JSON</button>
      <button class="btn rgb" type="button" onclick="downloadBlob('audit-sarif', '{safe_file_prefix}-forkpoint.sarif', 'application/sarif+json')">SARIF 2.1.0</button>
      <button class="btn" type="button" onclick="downloadBlob('audit-intoto', '{safe_file_prefix}-forkpoint.intoto.json', 'application/json')">in-toto v1</button>
      <button class="btn" type="button" onclick="downloadBlob('audit-markdown', '{safe_file_prefix}-forkpoint-pr.md', 'text/markdown')">PR Markdown</button>
      <button class="btn" type="button" onclick="downloadBlob('audit-mermaid', '{safe_file_prefix}-forkpoint.mmd', 'text/plain')">Mermaid</button>
      <button class="btn" type="button" onclick="downloadBlob('audit-csv', '{safe_file_prefix}-forkpoint.csv', 'text/csv')">CSV</button>
      <button class="btn" type="button" onclick="downloadAllTests()">Tests (.py)</button>
      <button class="btn" type="button" onclick="exportTriageDecisions()">Export Triage</button>
      <button class="btn" type="button" onclick="triggerTriageImport()">Import Triage</button>
      <input id="triage-file-input" type="file" accept=".json,application/json" style="display:none" onchange="handleTriageImportFile(this)">
      <button class="btn" type="button" data-copy="{esc(full_sha)}" onclick="copyFromAttr(this, 'Audit SHA-256 copied')">Copy SHA-256</button>
      <button class="btn" type="button" onclick="openDiffModal()">Compare Baseline (D)</button>
      <button class="btn" type="button" onclick="openPolicyModal()">Policy Gate (P)</button>
      <button class="btn" type="button" onclick="openCmdk()">Commands (&#8984;K)</button>
      <button class="btn" type="button" onclick="toggleTheme()" id="theme-btn">Dark Mode (T)</button>
      <button class="btn" type="button" onclick="toggleSidebar()">File Tree (B)</button>
      <button class="btn" type="button" onclick="toggleRgbAura()">RGB Aura</button>
      <button class="btn" type="button" onclick="toggleAllTests()">Tests</button>
      <button class="btn" type="button" onclick="openShortcuts()">Shortcuts (?)</button>
      <button class="btn" type="button" onclick="window.print()">Print / PDF</button>
    </div>
  </header>

  <section class="kpis">
    <div class="kpi"><div class="num" data-target="{summary.get("boundary_witnesses", 0)}">{summary.get("boundary_witnesses", 0)}</div><div class="lbl">Boundary Witnesses</div></div>
    <div class="kpi"><div class="num" data-target="{summary.get("stateful_witnesses", 0)}">{summary.get("stateful_witnesses", 0)}</div><div class="lbl">Stateful Witnesses</div></div>
    <div class="kpi"><div class="num" data-target="{summary.get("composed_witnesses", 0)}">{summary.get("composed_witnesses", 0)}</div><div class="lbl">Composed Witnesses</div></div>
    <div class="kpi"><div class="num" data-target="{invariant_total}">{invariant_total}</div><div class="lbl">Invariant Violations</div></div>
    <div class="kpi"><div class="num" data-target="{summary.get("historical_regressions", 0)}">{summary.get("historical_regressions", 0)}</div><div class="lbl">Commit Regressions</div></div>
  </section>

  <section class="charts-row" id="dist-chart">
    {lang_chart}
    {cat_chart}
  </section>
  {hotspot_html}

  <div class="workspace" id="workspace">
    <aside class="file-tree" id="file-tree" aria-label="File tree filter">
      <div class="tree-head"><span>Files ({len(file_counts)})</span><button class="mini-btn" type="button" onclick="resetFilters()">Reset</button></div>
      {file_tree_html}
    </aside>

    <main>
      <section class="filter-bar">
        <div class="pill-tabs" role="tablist">
          <button class="pill-tab active" data-kind-btn="all" type="button" onclick="setKind('all', this)">All ({total_cards})</button>
          <button class="pill-tab" data-kind-btn="stateful" type="button" onclick="setKind('stateful', this)">Stateful ({kind_counts.get("stateful", 0)})</button>
          <button class="pill-tab" data-kind-btn="boundary" type="button" onclick="setKind('boundary', this)">Boundary ({kind_counts.get("boundary", 0)})</button>
          <button class="pill-tab" data-kind-btn="composed" type="button" onclick="setKind('composed', this)">Composed ({kind_counts.get("composed", 0)})</button>
          <button class="pill-tab" data-kind-btn="invariant" type="button" onclick="setKind('invariant', this)">Invariants ({kind_counts.get("invariant", 0)})</button>
          <button class="pill-tab" data-kind-btn="regression" type="button" onclick="setKind('regression', this)">Regressions ({kind_counts.get("regression", 0)})</button>
        </div>
        <div class="card-actions">
          <select id="sort-select" class="triage-select" aria-label="Sort findings" onchange="sortCards(this.value)">
            <option value="default">Sort: Default</option>
            <option value="severity">Sort: Blocking First</option>
            <option value="file">Sort: File (A-Z)</option>
            <option value="lang">Sort: Language</option>
            <option value="triage">Sort: Triage Status</option>
          </select>
          <button class="mini-btn" id="compact-btn" type="button" onclick="toggleCompactView()">Compact View</button>
          <input id="q" class="search" type="search" placeholder="Search file, function, language... (/)" oninput="filterCards()">
        </div>
      </section>
      <section class="filter-bar">
        <div class="triage-tabs" role="group" aria-label="Finding triage filter">
          <span class="muted">Triage:</span>
          <button class="pill-tab active" data-triage-btn="all" type="button" onclick="setTriageFilter('all', this)">All (<span id="tc-all">{total_cards}</span>)</button>
          <button class="pill-tab" data-triage-btn="open" type="button" onclick="setTriageFilter('open', this)">Open (<span id="tc-open">{total_cards}</span>)</button>
          <button class="pill-tab" data-triage-btn="reviewed" type="button" onclick="setTriageFilter('reviewed', this)">Reviewed (<span id="tc-reviewed">0</span>)</button>
          <button class="pill-tab" data-triage-btn="flagged" type="button" onclick="setTriageFilter('flagged', this)">Flagged (<span id="tc-flagged">0</span>)</button>
          <button class="pill-tab" data-triage-btn="muted" type="button" onclick="setTriageFilter('muted', this)">Muted (<span id="tc-muted">0</span>)</button>
          <span class="readiness-pill" id="live-readiness" title="Live score excluding muted cards; verified Health Score remains immutable">Readiness: {health_score}/100 ({health_grade})</span>
          <span class="bulk-actions">
            <button class="mini-btn inspect-btn" type="button" data-preset-btn="blocking" onclick="applyPreset('blocking', this)">Blocking Only</button>
            <button class="mini-btn inspect-btn" type="button" data-preset-btn="needs_review" onclick="applyPreset('needs_review', this)">Needs Review</button>
            <button class="mini-btn inspect-btn" type="button" data-preset-btn="with_notes" onclick="applyPreset('with_notes', this)">With Notes</button>
            <button class="mini-btn" type="button" onclick="bulkSetTriage('reviewed')">Review Visible</button>
            <button class="mini-btn" type="button" onclick="bulkSetTriage('muted')">Mute Visible</button>
            <button class="mini-btn" type="button" onclick="bulkSetTriage('open')">Reset Visible</button>
          </span>
        </div>
        <div class="active-filters" id="active-filters">Showing <strong id="visible-count">{total_cards}</strong> of {total_cards}</div>
      </section>

      <section class="grid" id="cards">{"".join(cards_html) or '<div class="card">No supported witnesses found in committed sources.</div>'}</section>

      <div class="section-head">
        <h2>Exported Regression Tests</h2>
        <div class="card-actions">
          <span class="muted">{len(tests_html)} test file(s) ready for review</span>
          <button class="mini-btn inspect-btn" type="button" onclick="downloadAllTests()">Download All Tests (.py)</button>
        </div>
      </div>
      <section id="tests">{"".join(tests_html) or '<p class="muted">No exportable Python witnesses found.</p>'}</section>
    </main>
  </div>
</div>

<div id="toast" class="toast" role="status" aria-live="polite"></div>

<div id="inspector" class="modal-backdrop" onclick="if(event.target===this)closeInspector()">
  <div class="modal" role="dialog" aria-modal="true" aria-labelledby="inspector-title">
    <div class="modal-head">
      <h3 id="inspector-title">Witness Inspector</h3>
      <button class="mini-btn" type="button" onclick="closeInspector()">Close</button>
    </div>
    <pre><code id="inspector-body"></code></pre>
  </div>
</div>

<div id="cmdk" class="modal-backdrop" onclick="if(event.target===this)closeCmdk()">
  <div class="modal" role="dialog" aria-modal="true" aria-labelledby="cmdk-title">
    <div class="modal-head">
      <h3 id="cmdk-title">Command Palette</h3>
      <button class="mini-btn" type="button" onclick="closeCmdk()">Esc</button>
    </div>
    <input id="cmdk-input" class="cmdk-input" type="search" placeholder="Type a command..." oninput="filterCmdk()">
    <div class="cmdk-list" id="cmdk-list">
      <button class="cmdk-item" type="button" onclick="closeCmdk();toggleTheme()"><span>Toggle Dark / Light Theme</span><kbd class="kbd">T</kbd></button>
      <button class="cmdk-item" type="button" onclick="closeCmdk();toggleSidebar()"><span>Toggle File Tree Sidebar</span><kbd class="kbd">B</kbd></button>
      <button class="cmdk-item" type="button" onclick="closeCmdk();resetFilters()"><span>Reset All Filters</span><kbd class="kbd">All</kbd></button>
      <button class="cmdk-item" type="button" onclick="closeCmdk();exportTriageDecisions()"><span>Export Triage &amp; SARIF Suppressions JSON</span><kbd class="kbd">Triage</kbd></button>
      <button class="cmdk-item" type="button" onclick="closeCmdk();triggerTriageImport()"><span>Import Triage &amp; Reviewer Notes JSON</span><kbd class="kbd">Import</kbd></button>
      <button class="cmdk-item" type="button" onclick="closeCmdk();downloadAllTests()"><span>Download Combined Regression Test Suite (.py)</span><kbd class="kbd">.py</kbd></button>
      <button class="cmdk-item" type="button" onclick="closeCmdk();downloadBlob('audit-markdown', '{safe_file_prefix}-forkpoint-pr.md', 'text/markdown')"><span>Download PR Markdown Summary</span><kbd class="kbd">.md</kbd></button>
      <button class="cmdk-item" type="button" onclick="closeCmdk();downloadBlob('audit-mermaid', '{safe_file_prefix}-forkpoint.mmd', 'text/plain')"><span>Download Mermaid stateDiagram-v2</span><kbd class="kbd">.mmd</kbd></button>
      <button class="cmdk-item" type="button" onclick="closeCmdk();downloadBlob('audit-csv', '{safe_file_prefix}-forkpoint.csv', 'text/csv')"><span>Download Findings CSV</span><kbd class="kbd">.csv</kbd></button>
      <button class="cmdk-item" type="button" onclick="closeCmdk();downloadBlob('audit-sarif', '{safe_file_prefix}-forkpoint.sarif', 'application/sarif+json')"><span>Download SARIF 2.1.0</span><kbd class="kbd">.sarif</kbd></button>
      <button class="cmdk-item" type="button" onclick="closeCmdk();downloadBlob('audit-json', '{safe_file_prefix}-forkpoint-audit.json', 'application/json')"><span>Download JSON Audit Report</span><kbd class="kbd">.json</kbd></button>
      <button class="cmdk-item" type="button" onclick="closeCmdk();toggleAllTests()"><span>Expand / Collapse Regression Tests</span><kbd class="kbd">Tests</kbd></button>
      <button class="cmdk-item" type="button" onclick="closeCmdk();toggleRgbAura()"><span>Toggle RGB Aura</span><kbd class="kbd">UI</kbd></button>
      <button class="cmdk-item" type="button" onclick="closeCmdk();openDiffModal()"><span>Compare Against Baseline audit.json</span><kbd class="kbd">D</kbd></button>
      <button class="cmdk-item" type="button" onclick="closeCmdk();openPolicyModal()"><span>Simulate CI Policy Gate &amp; Generate CLI</span><kbd class="kbd">P</kbd></button>
      <button class="cmdk-item" type="button" onclick="closeCmdk();openShortcuts()"><span>Keyboard Shortcuts Cheatsheet</span><kbd class="kbd">?</kbd></button>
      <button class="cmdk-item" type="button" onclick="closeCmdk();window.print()"><span>Print / Save PDF</span><kbd class="kbd">Print</kbd></button>
    </div>
  </div>
</div>
<div id="diff-modal" class="modal-backdrop" onclick="if(event.target===this)closeDiffModal()">
  <div class="modal" role="dialog" aria-modal="true" aria-labelledby="diff-title">
    <div class="modal-head">
      <h3 id="diff-title">Offline Baseline Diff (Compare Runs)</h3>
      <button class="mini-btn" type="button" onclick="closeDiffModal()">Esc</button>
    </div>
    <p class="muted">Select any prior Forkpoint <code>audit.json</code> from your computer to classify <strong>NEW</strong>, <strong>RESOLVED</strong>, and <strong>PERSISTENT</strong> findings locally (zero upload, zero network).</p>
    <input id="diff-file-input" class="diff-file-input" type="file" accept=".json,application/json" onchange="handleBaselineFile(this)">
    <div id="diff-results" style="margin-top:12px;"><p class="muted">No baseline loaded yet.</p></div>
  </div>
</div>
<div id="sim-modal" class="modal-backdrop" onclick="if(event.target===this)closeSimulator()">
  <div class="modal" role="dialog" aria-modal="true" aria-labelledby="sim-title">
    <div class="modal-head">
      <h3 id="sim-title">Witness What-If Boundary Simulator</h3>
      <button class="mini-btn" type="button" onclick="closeSimulator()">Esc</button>
    </div>
    <p class="muted" id="sim-meta">Scrub input values around the boundary to watch the actual guard and off-by-one rival mutant diverge (100% offline, zero execution).</p>
    <div class="sim-controls">
      <label for="sim-num" class="muted" id="sim-param-lbl">Input:</label>
      <input id="sim-slider" class="sim-slider" type="range" step="1" oninput="updateSimulator(this.value)">
      <input id="sim-num" class="sim-num" type="number" step="1" oninput="updateSimulator(this.value)">
      <button class="mini-btn" type="button" onclick="stepSim(-1)">-1</button>
      <button class="mini-btn inspect-btn" type="button" onclick="jumpSimBoundary()">Boundary</button>
      <button class="mini-btn" type="button" onclick="stepSim(1)">+1</button>
    </div>
    <div class="sim-grid">
      <div class="sim-panel" id="sim-actual-panel">
        <h4>Actual Code Guard</h4>
        <code id="sim-actual-expr"></code>
        <div class="sim-outcome" id="sim-actual-out"></div>
      </div>
      <div class="sim-panel" id="sim-rival-panel">
        <h4>Off-by-One Rival Mutant</h4>
        <code id="sim-rival-expr"></code>
        <div class="sim-outcome" id="sim-rival-out"></div>
      </div>
    </div>
    <div class="sim-verdict" id="sim-verdict"></div>
  </div>
</div>
<div id="policy-modal" class="modal-backdrop" onclick="if(event.target===this)closePolicyModal()">
  <div class="modal" role="dialog" aria-modal="true" aria-labelledby="policy-title">
    <div class="modal-head">
      <h3 id="policy-title">Interactive CI Policy Gate Simulator</h3>
      <button class="mini-btn" type="button" onclick="closePolicyModal()">Esc</button>
    </div>
    <p class="muted">Tune blocking rules and minimum Health Score against this audit to preview CI pass/fail status and generate the exact CLI command.</p>
    <div class="policy-checks">
      <label class="policy-chk"><input type="checkbox" id="pol-regressions" checked onchange="evaluatePolicySim()"> Fail on Regressions</label>
      <label class="policy-chk"><input type="checkbox" id="pol-contracts" checked onchange="evaluatePolicySim()"> Fail on Contracts</label>
      <label class="policy-chk"><input type="checkbox" id="pol-trojan_source" checked onchange="evaluatePolicySim()"> Fail on Trojan Source</label>
      <label class="policy-chk"><input type="checkbox" id="pol-redos" checked onchange="evaluatePolicySim()"> Fail on ReDoS</label>
      <label class="policy-chk"><input type="checkbox" id="pol-dead_states" checked onchange="evaluatePolicySim()"> Fail on Dead States</label>
      <label class="policy-chk"><input type="checkbox" id="pol-idempotence" onchange="evaluatePolicySim()"> Fail on Idempotence</label>
      <label class="policy-chk"><input type="checkbox" id="pol-commutativity" onchange="evaluatePolicySim()"> Fail on Commutativity</label>
      <label class="policy-chk"><input type="checkbox" id="pol-use-readiness" onchange="evaluatePolicySim()"> Exclude Muted Cards</label>
    </div>
    <div class="sim-controls">
      <label for="pol-min-health" class="muted">Min Health Score: <strong id="pol-min-health-val">75</strong></label>
      <input id="pol-min-health" class="sim-slider" type="range" min="0" max="100" step="5" value="75" oninput="evaluatePolicySim()">
    </div>
    <div class="sim-verdict" id="policy-verdict"></div>
    <div class="policy-cli" id="policy-cli"></div>
    <div style="margin-top:10px;display:flex;gap:8px;justify-content:flex-end;">
      <button class="mini-btn inspect-btn" type="button" onclick="copyPolicyCli()">Copy CLI Command</button>
    </div>
  </div>
</div>
<div id="shortcuts-modal" class="modal-backdrop" onclick="if(event.target===this)closeShortcuts()">
  <div class="modal" role="dialog" aria-modal="true" aria-labelledby="shortcuts-title">
    <div class="modal-head">
      <h3 id="shortcuts-title">Keyboard Shortcuts</h3>
      <button class="mini-btn" type="button" onclick="closeShortcuts()">Esc</button>
    </div>
    <p class="muted">Fast offline navigation across witnesses, filters, rapid triage, policy gate, and exports.</p>
    <div class="kbd-grid">
      <div class="kbd-row"><span>Command Palette</span><kbd class="kbd">&#8984;K / Ctrl+K</kbd></div>
      <div class="kbd-row"><span>Focus Search</span><kbd class="kbd">/</kbd></div>
      <div class="kbd-row"><span>Next / Previous Finding</span><kbd class="kbd">J / K</kbd></div>
      <div class="kbd-row"><span>Triage Focused (Reviewed/Flag/Mute/Open)</span><kbd class="kbd">R / F / M / O</kbd></div>
      <div class="kbd-row"><span>Inspect Focused Finding</span><kbd class="kbd">Enter</kbd></div>
      <div class="kbd-row"><span>Toggle Dark / Light Theme</span><kbd class="kbd">T</kbd></div>
      <div class="kbd-row"><span>Toggle File Tree Sidebar</span><kbd class="kbd">B</kbd></div>
      <div class="kbd-row"><span>Compare Baseline Diff</span><kbd class="kbd">D</kbd></div>
      <div class="kbd-row"><span>CI Policy Gate Simulator</span><kbd class="kbd">P</kbd></div>
      <div class="kbd-row"><span>Keyboard Shortcuts</span><kbd class="kbd">?</kbd></div>
      <div class="kbd-row"><span>Close Active Modal</span><kbd class="kbd">Esc</kbd></div>
    </div>
  </div>
</div>

<script type="application/json" id="audit-json">{report_json_embed}</script>
<script type="application/json" id="audit-sarif">{sarif_json_embed}</script>
<script type="application/json" id="audit-intoto">{intoto_json_embed}</script>
<script type="text/plain" id="audit-markdown">{markdown_embed}</script>
<script type="text/plain" id="audit-mermaid">{mermaid_embed}</script>
<script type="text/plain" id="audit-csv">{csv_embed}</script>
<script>
const TRIAGE_STORAGE = '{storage_key}';
const NOTES_STORAGE = '{notes_storage_key}';
const THEME_STORAGE = 'forkpoint_theme';
let activeKind = 'all';
let activeFile = '';
let activeLang = '';
let activeTriage = 'all';
let activePreset = '';
let toastTimer = null;

function safeGetStorage(k) {{ try {{ return localStorage.getItem(k); }} catch (e) {{ return null; }} }}
function safeSetStorage(k, v) {{ try {{ localStorage.setItem(k, v); }} catch (e) {{}} }}

function loadTriage() {{
  try {{ return JSON.parse(safeGetStorage(TRIAGE_STORAGE) || '{{}}'); }} catch (e) {{ return {{}}; }}
}}
function saveTriage(map) {{ safeSetStorage(TRIAGE_STORAGE, JSON.stringify(map)); }}
function loadNotes() {{
  try {{ return JSON.parse(safeGetStorage(NOTES_STORAGE) || '{{}}'); }} catch (e) {{ return {{}}; }}
}}
function saveNotes(map) {{ safeSetStorage(NOTES_STORAGE, JSON.stringify(map)); }}
function applySavedTriage() {{
  const map = loadTriage();
  const notes = loadNotes();
  for (const card of document.querySelectorAll('#cards .card[data-id]')) {{
    const state = map[card.dataset.id] || 'open';
    card.dataset.triage = state;
    const sel = card.querySelector('.triage-select');
    if (sel) sel.value = state;
    const noteVal = notes[card.dataset.id] || '';
    card.dataset.note = noteVal;
    const inp = card.querySelector('.card-note');
    if (inp) inp.value = noteVal;
  }}
  updateTriageCounts();
}}
function setCardTriage(sel) {{
  const card = sel.closest('.card');
  if (!card) return;
  const state = sel.value || 'open';
  card.dataset.triage = state;
  const map = loadTriage();
  if (state === 'open') delete map[card.dataset.id]; else map[card.dataset.id] = state;
  saveTriage(map);
  updateTriageCounts();
  filterCards();
  showToast('Marked as ' + state);
}}
function setCardNote(inp) {{
  const card = inp.closest('.card');
  if (!card) return;
  const val = String(inp.value || '').trim();
  card.dataset.note = val;
  const notes = loadNotes();
  if (!val) delete notes[card.dataset.id]; else notes[card.dataset.id] = val;
  saveNotes(notes);
}}
function bulkSetTriage(state) {{
  const map = loadTriage();
  let changed = 0;
  for (const card of document.querySelectorAll('#cards .card[data-id]')) {{
    if (card.style.display === 'none') continue;
    card.dataset.triage = state;
    const sel = card.querySelector('.triage-select');
    if (sel) sel.value = state;
    if (state === 'open') delete map[card.dataset.id]; else map[card.dataset.id] = state;
    changed += 1;
  }}
  saveTriage(map);
  updateTriageCounts();
  filterCards();
  showToast('Updated ' + changed + ' visible finding(s) to ' + state);
  return changed;
}}
function gradeForScore(score) {{
  if (score >= 90) return 'A';
  if (score >= 75) return 'B';
  if (score >= 55) return 'C';
  if (score >= 35) return 'D';
  return 'F';
}}
function updateTriageCounts() {{
  const counts = {{ all: 0, open: 0, reviewed: 0, flagged: 0, muted: 0 }};
  const activeIssues = {{ contract: 0, regression: 0, dead_state: 0, commutativity: 0, idempotence: 0 }};
  for (const card of document.querySelectorAll('#cards .card[data-id]')) {{
    counts.all += 1;
    const s = card.dataset.triage || 'open';
    counts[s] = (counts[s] || 0) + 1;
    if (s !== 'muted') {{
      const sc = card.dataset.scoreCat || 'witness';
      if (sc in activeIssues) activeIssues[sc] += 1;
    }}
  }}
  for (const k of Object.keys(counts)) {{
    const el = document.getElementById('tc-' + k);
    if (el) el.textContent = counts[k];
  }}
  const deduct = Math.min(60, activeIssues.contract * 20)
    + Math.min(45, activeIssues.regression * 15)
    + Math.min(30, activeIssues.dead_state * 10)
    + Math.min(24, activeIssues.commutativity * 8)
    + Math.min(24, activeIssues.idempotence * 8);
  const liveScore = Math.max(0, Math.min(100, 100 - deduct));
  const pill = document.getElementById('live-readiness');
  if (pill) {{
    pill.textContent = 'Readiness: ' + liveScore + '/100 (' + gradeForScore(liveScore) + ')'
      + (counts.muted > 0 ? ' · ' + counts.muted + ' muted' : '');
  }}
}}
let _modalReturnFocus = null;
let _activeModalId = '';
const _MODAL_IDS = ['inspector', 'cmdk', 'diff-modal', 'sim-modal', 'policy-modal', 'shortcuts-modal'];
function _getModalFocusables(modalEl) {{
  if (!modalEl || !modalEl.querySelectorAll) return [];
  return Array.from(modalEl.querySelectorAll('button:not([disabled]), input:not([disabled]), select:not([disabled]), textarea:not([disabled]), [tabindex]:not([tabindex="-1"])'))
    .filter(el => el.style.display !== 'none');
}}
function openModalById(id, focusEl) {{
  const el = document.getElementById(id);
  if (!el) return;
  if (!_activeModalId && document.activeElement) _modalReturnFocus = document.activeElement;
  _activeModalId = id;
  el.classList.add('open');
  const target = focusEl || _getModalFocusables(el)[0];
  if (target && target.focus) setTimeout(() => target.focus(), 15);
}}
function closeModalById(id) {{
  const el = document.getElementById(id);
  if (!el || !el.classList.contains('open')) return;
  el.classList.remove('open');
  const stillOpen = _MODAL_IDS.find(mid => {{ const m = document.getElementById(mid); return m && m.classList.contains('open'); }});
  _activeModalId = stillOpen || '';
  if (!_activeModalId && _modalReturnFocus && _modalReturnFocus.focus) {{
    const prev = _modalReturnFocus;
    _modalReturnFocus = null;
    setTimeout(() => prev.focus(), 10);
  }}
}}
function openDiffModal() {{ openModalById('diff-modal', document.getElementById('diff-file-input')); }}
function closeDiffModal() {{ closeModalById('diff-modal'); }}
function escHtml(s) {{
  return String(s == null ? '' : s).replace(/&/g,'&amp;').replace(/</g,'&lt;').replace(/>/g,'&gt;').replace(/"/g,'&quot;');
}}
function extractFindingMap(rep) {{
  const out = new Map();
  const add = (cat, parts, blocking, path, fn, detail) => {{
    const key = JSON.stringify([cat, parts]);
    out.set(key, {{ category: cat, blocking, path: path || '', fn: fn || '', detail: detail || '' }});
  }};
  for (const cv of (rep.contract_violations || [])) {{
    add('contract', [cv.rule_id, cv.path, cv.function, cv.kind], true, cv.path, cv.function, (cv.rule_id || '') + ': ' + (cv.reason || ''));
  }}
  for (const ts of (rep.trojan_source_findings || [])) {{
    add('trojan_source', [ts.path, ts.line, ts.kind, ts.cve], true, ts.path, ts.kind || 'unicode', (ts.cve || 'Unicode') + ': ' + (ts.escaped_line || ''));
  }}
  for (const rd of (rep.redos_findings || [])) {{
    add('redos', [rd.path, rd.line, rd.kind, rd.pattern], true, rd.path, rd.call || 'regex', (rd.kind || 'regex') + ': ' + (rd.pattern || ''));
  }}
  for (const r of (rep.historical_regressions || [])) {{
    add('regression', [r.path, r.function, r.events], true, r.path, r.function, 'events=' + JSON.stringify(r.events || []));
  }}
  for (const i of (rep.idempotence_findings || [])) {{
    if (i.status === 'counterexample') add('idempotence', [i.path, i.function, i.events], true, i.path, i.function, 'events=' + JSON.stringify(i.events || []));
  }}
  for (const c of (rep.commutativity_findings || [])) {{
    if (c.status === 'counterexample') add('commutativity', [c.path, c.function, c.order_ab, c.order_ba], true, c.path, c.function, JSON.stringify(c.order_ab) + ' vs ' + JSON.stringify(c.order_ba));
  }}
  for (const rf of (rep.reachability_findings || [])) {{
    if (rf.status === 'dead_states_detected') add('dead_state', [rf.path, rf.function, rf.unreachable_declared_states], true, rf.path, rf.function, 'unreachable=' + JSON.stringify(rf.unreachable_declared_states || []));
  }}
  for (const cw of (rep.composed_witnesses || [])) {{
    add('composed', [cw.path, cw.function, cw.argument], false, cw.path, cw.function, 'arg=' + cw.argument);
  }}
  for (const sw of (rep.stateful_witnesses || [])) {{
    add('stateful', [sw.path, sw.function, sw.hypothesis], false, sw.path, sw.function, sw.hypothesis || '');
  }}
  for (const bw of (rep.boundary_witnesses || [])) {{
    add('boundary', [bw.path, bw.function, bw.parameter, bw.comparison, bw.argument], false, bw.path, bw.function, (bw.parameter || '') + ' ' + (bw.comparison || '') + ' ' + bw.argument);
  }}
  return out;
}}
function renderDiffSummary(baseRep, currRep) {{
  const baseMap = extractFindingMap(baseRep);
  const currMap = extractFindingMap(currRep);
  const news = [], resolved = [], persistent = [];
  for (const [k, v] of currMap.entries()) {{
    if (baseMap.has(k)) persistent.push(v); else news.push(v);
  }}
  for (const [k, v] of baseMap.entries()) {{
    if (!currMap.has(k)) resolved.push(v);
  }}
  const newBlock = news.filter(x => x.blocking).length;
  const rows = [];
  for (const it of news.slice(0, 25)) {{
    rows.push('<div class="diff-row new"><strong>NEW</strong> [' + escHtml(it.category) + '] <code>' + escHtml(it.path) + '</code> &middot; <code>' + escHtml(it.fn) + '</code> — ' + escHtml(it.detail) + '</div>');
  }}
  for (const it of resolved.slice(0, 25)) {{
    rows.push('<div class="diff-row resolved"><strong>RESOLVED</strong> [' + escHtml(it.category) + '] <code>' + escHtml(it.path) + '</code> &middot; <code>' + escHtml(it.fn) + '</code> — ' + escHtml(it.detail) + '</div>');
  }}
  const baseRev = escHtml(String(baseRep.revision || 'baseline').slice(0, 12));
  const currRev = escHtml(String(currRep.revision || 'current').slice(0, 12));
  document.getElementById('diff-results').innerHTML =
    '<div class="muted">Comparing <code>' + baseRev + '</code> &rarr; <code>' + currRev + '</code></div>' +
    '<div class="diff-kpis">' +
    '<div class="diff-kpi new"><div class="v">' + news.length + '</div><div class="k">New</div></div>' +
    '<div class="diff-kpi new"><div class="v">' + newBlock + '</div><div class="k">New Blocking</div></div>' +
    '<div class="diff-kpi resolved"><div class="v">' + resolved.length + '</div><div class="k">Resolved</div></div>' +
    '<div class="diff-kpi"><div class="v">' + persistent.length + '</div><div class="k">Persistent</div></div>' +
    '</div>' +
    (rows.length ? '<div class="diff-list">' + rows.join('') + '</div>' : '<p class="muted">Zero added or resolved findings between these runs.</p>');
}}
function handleBaselineFile(input) {{
  const file = input.files && input.files[0];
  if (!file) return;
  const reader = new FileReader();
  reader.onload = () => {{
    try {{
      const baseRep = JSON.parse(String(reader.result || '{{}}'));
      const currRep = JSON.parse(document.getElementById('audit-json').textContent || '{{}}');
      renderDiffSummary(baseRep, currRep);
      showToast('Baseline loaded: ' + file.name);
    }} catch (err) {{
      document.getElementById('diff-results').innerHTML = '<p style="color:#f43f5e;">Invalid audit JSON: ' + escHtml(err.message) + '</p>';
    }}
  }};
  reader.readAsText(file);
}}

function openInspector(btn) {{
  const raw = btn.getAttribute('data-copy') || '{{}}';
  const title = btn.getAttribute('data-title') || 'Witness Inspector';
  document.getElementById('inspector-title').textContent = title + ' — Evidence & Payload';
  try {{
    document.getElementById('inspector-body').textContent = JSON.stringify(JSON.parse(raw), null, 2);
  }} catch (e) {{
    document.getElementById('inspector-body').textContent = raw;
  }}
  openModalById('inspector');
}}
function closeInspector() {{ closeModalById('inspector'); }}

function openCmdk() {{
  const inp = document.getElementById('cmdk-input');
  inp.value = '';
  filterCmdk();
  openModalById('cmdk', inp);
}}
function closeCmdk() {{ closeModalById('cmdk'); }}
function filterCmdk() {{
  const q = document.getElementById('cmdk-input').value.trim().toLowerCase();
  for (const item of document.querySelectorAll('#cmdk-list .cmdk-item')) {{
    item.style.display = !q || item.textContent.toLowerCase().includes(q) ? '' : 'none';
  }}
}}

function toggleTheme() {{
  const htmlEl = document.documentElement;
  const next = htmlEl.getAttribute('data-theme') === 'dark' ? 'light' : 'dark';
  htmlEl.setAttribute('data-theme', next);
  safeSetStorage(THEME_STORAGE, next);
  const btn = document.getElementById('theme-btn');
  if (btn) btn.textContent = next === 'dark' ? 'Light Mode (T)' : 'Dark Mode (T)';
  showToast('Theme: ' + next);
}}
function toggleSidebar() {{
  document.getElementById('workspace').classList.toggle('sidebar-collapsed');
}}
function focusTraceNode(node) {{
  const block = node.closest('.trace-block');
  if (!block) return;
  const wasFocused = node.classList.contains('focused');
  for (const n of block.querySelectorAll('.trace-node')) {{
    n.classList.remove('focused', 'dimmed');
  }}
  const cap = block.querySelector('.trace-detail');
  if (wasFocused) {{
    if (cap) cap.textContent = 'Click any state node to inspect transition step';
    return;
  }}
  for (const n of block.querySelectorAll('.trace-node')) {{
    n.classList.add(n === node ? 'focused' : 'dimmed');
  }}
  if (cap) cap.textContent = node.dataset.detail || 'Selected state';
}}

let simWitness = null;
function rivalOp(op) {{
  const map = {{ '<': '<=', '<=': '<', '>': '>=', '>=': '>' }};
  return map[op] || op;
}}
function evalCmp(val, op, bound) {{
  if (op === '<') return val < bound;
  if (op === '<=') return val <= bound;
  if (op === '>') return val > bound;
  if (op === '>=') return val >= bound;
  return val === bound;
}}
function openSimulator(btn) {{
  try {{
    simWitness = JSON.parse(btn.getAttribute('data-copy') || '{{}}');
  }} catch (e) {{
    showToast('Unable to parse witness');
    return;
  }}
  const bound = Number(simWitness.argument);
  const param = simWitness.parameter || 'x';
  const fn = simWitness.function || param;
  const lang = simWitness.language || 'Code';
  document.getElementById('sim-title').textContent = 'What-If Simulator: ' + fn + ' (' + lang + ')';
  document.getElementById('sim-meta').textContent = (simWitness.path || '') + ':' + (simWitness.line || '') + ' — scrub ' + param + ' around boundary ' + bound;
  document.getElementById('sim-param-lbl').textContent = param + ' =';
  const slider = document.getElementById('sim-slider');
  const num = document.getElementById('sim-num');
  const minVal = bound - 5;
  const maxVal = bound + 5;
  if (slider) {{ slider.min = String(minVal); slider.max = String(maxVal); slider.value = String(bound); }}
  if (num) {{ num.value = String(bound); }}
  updateSimulator(bound);
  openModalById('sim-modal', document.getElementById('sim-slider'));
}}
function closeSimulator() {{ closeModalById('sim-modal'); }}
function stepSim(delta) {{
  if (!simWitness) return;
  const num = document.getElementById('sim-num');
  const cur = Number(num ? num.value : simWitness.argument);
  updateSimulator((isNaN(cur) ? Number(simWitness.argument) : cur) + delta);
}}
function jumpSimBoundary() {{
  if (!simWitness) return;
  updateSimulator(Number(simWitness.argument));
}}
function updateSimulator(rawVal) {{
  if (!simWitness) return;
  const v = Number(rawVal);
  if (isNaN(v)) return;
  const bound = Number(simWitness.argument);
  const op = String(simWitness.comparison || '>=');
  const rop = rivalOp(op);
  const param = String(simWitness.parameter || 'x');
  const slider = document.getElementById('sim-slider');
  const num = document.getElementById('sim-num');
  if (slider && v >= Number(slider.min) && v <= Number(slider.max)) slider.value = String(v);
  if (num) num.value = String(v);
  const actAtB = evalCmp(bound, op, bound);
  const actRes = evalCmp(v, op, bound);
  const rivRes = evalCmp(v, rop, bound);
  const actOut = actRes === actAtB ? simWitness.expected : simWitness.alternative;
  const rivOut = rivRes === actAtB ? simWitness.expected : simWitness.alternative;
  const diverges = actRes !== rivRes;
  document.getElementById('sim-actual-expr').textContent = param + ' ' + op + ' ' + bound + '  ->  ' + String(actRes);
  document.getElementById('sim-rival-expr').textContent = param + ' ' + rop + ' ' + bound + '  ->  ' + String(rivRes);
  document.getElementById('sim-actual-out').textContent = JSON.stringify(actOut);
  document.getElementById('sim-rival-out').textContent = JSON.stringify(rivOut);
  const ap = document.getElementById('sim-actual-panel');
  const rp = document.getElementById('sim-rival-panel');
  const vd = document.getElementById('sim-verdict');
  if (ap) {{ ap.classList.toggle('diverge', diverges); ap.classList.toggle('agree', !diverges); }}
  if (rp) {{ rp.classList.toggle('diverge', diverges); rp.classList.toggle('agree', !diverges); }}
  if (vd) {{
    vd.className = 'sim-verdict ' + (diverges ? 'diverge' : 'agree');
    vd.textContent = diverges
      ? 'DISTINGUISHING WITNESS (' + param + ' = ' + v + '): Actual and off-by-one rival diverge!'
      : 'Models Agree (' + param + ' = ' + v + '): Both actual and rival return ' + JSON.stringify(actOut) + '.';
  }}
}}

function buildTriageExport() {{
  const rep = JSON.parse(document.getElementById('audit-json').textContent || '{{}}');
  const counts = {{ open: 0, reviewed: 0, flagged: 0, muted: 0 }};
  const decisions = [];
  for (const card of document.querySelectorAll('#cards .card[data-id]')) {{
    const state = card.dataset.triage || 'open';
    const note = String(card.dataset.note || '').trim();
    counts[state] = (counts[state] || 0) + 1;
    if (state !== 'open' || note) {{
      const item = {{
        id: card.dataset.id,
        path: card.dataset.path || '',
        kind: card.dataset.kind || '',
        triage: state,
        sarif_status: state === 'muted' ? 'suppressed' : (state === 'reviewed' ? 'reviewed' : (state === 'flagged' ? 'action_required' : 'open'))
      }};
      if (note) item.note = note;
      if (state === 'muted') {{
        item.sarif_suppressions = [{{ kind: 'external', status: 'accepted', justification: note || 'Muted in Forkpoint dashboard triage' }}];
      }}
      decisions.push(item);
    }}
  }}
  const pill = document.getElementById('live-readiness');
  return {{
    schema: 'forkpoint.triage.v1',
    repo: rep.repo || '',
    revision: rep.revision || '',
    audit_sha256: rep.audit_sha256 || '',
    live_readiness: pill ? pill.textContent : '',
    counts: counts,
    decisions: decisions
  }};
}}
function exportTriageDecisions() {{
  const payload = buildTriageExport();
  const data = JSON.stringify(payload, null, 2);
  const filename = '{safe_file_prefix}-forkpoint-triage.json';
  const blob = new Blob([data], {{ type: 'application/json' }});
  const url = URL.createObjectURL(blob);
  const a = document.createElement('a');
  a.href = url; a.download = filename; a.click();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
  showToast('Exported ' + payload.decisions.length + ' triage decision(s)');
  return payload;
}}
function triggerTriageImport() {{
  const inp = document.getElementById('triage-file-input');
  if (inp) inp.click();
}}
function applyTriagePayload(payload) {{
  if (!payload || !Array.isArray(payload.decisions)) return 0;
  const map = loadTriage();
  const notes = loadNotes();
  const byId = new Map();
  for (const card of document.querySelectorAll('#cards .card[data-id]')) byId.set(card.dataset.id, card);
  let applied = 0;
  for (const dec of payload.decisions) {{
    const card = byId.get(dec.id);
    if (!card) continue;
    const state = ['open', 'reviewed', 'flagged', 'muted'].includes(dec.triage) ? dec.triage : 'open';
    card.dataset.triage = state;
    const sel = card.querySelector('.triage-select');
    if (sel) sel.value = state;
    if (state === 'open') delete map[dec.id]; else map[dec.id] = state;
    const noteVal = String(dec.note || '').trim();
    card.dataset.note = noteVal;
    const nInp = card.querySelector('.card-note');
    if (nInp) nInp.value = noteVal;
    if (!noteVal) delete notes[dec.id]; else notes[dec.id] = noteVal;
    applied += 1;
  }}
  saveTriage(map);
  saveNotes(notes);
  updateTriageCounts();
  filterCards();
  showToast('Imported ' + applied + ' triage decision(s)');
  return applied;
}}
function handleTriageImportFile(input) {{
  const file = input.files && input.files[0];
  if (!file) return;
  const reader = new FileReader();
  reader.onload = () => {{
    try {{
      const payload = JSON.parse(String(reader.result || '{{}}'));
      applyTriagePayload(payload);
    }} catch (err) {{
      showToast('Invalid triage JSON: ' + err.message);
    }}
  }};
  reader.readAsText(file);
}}
function buildFindingIssueMarkdown(card, rawObj, title) {{
  const rep = JSON.parse(document.getElementById('audit-json').textContent || '{{}}');
  const path = (card && card.dataset.path) || (rawObj && rawObj.path) || 'unknown';
  const triage = (card && card.dataset.triage) || 'open';
  const note = String((card && card.dataset.note) || '').trim();
  const lines = [
    '### [Forkpoint] ' + (title || 'Behavioral Finding') + ' in `' + path + '`',
    '',
    '- **Repository**: `' + (rep.repo || 'unknown') + '` (`' + String(rep.revision || '').slice(0, 12) + '`)',
    '- **Triage Status**: `' + triage + '`',
    '- **Audit SHA-256**: `' + String(rep.audit_sha256 || '').slice(0, 16) + '`'
  ];
  if (rawObj && rawObj.function) lines.push('- **Function**: `' + rawObj.function + '`');
  if (rawObj && rawObj.comparison !== undefined) {{
    lines.push('- **Boundary Witness**: `' + (rawObj.parameter || 'x') + ' ' + rawObj.comparison + ' ' + rawObj.argument + '` (expected `' + JSON.stringify(rawObj.expected) + '` vs rival `' + JSON.stringify(rawObj.alternative) + '`)');
  }} else if (rawObj && rawObj.reason) {{
    lines.push('- **Reason**: ' + rawObj.reason);
  }}
  if (note) lines.push('- **Reviewer Note**: ' + note);
  return lines.join('\\n');
}}
function copyFindingIssue(btn) {{
  const card = btn.closest('.card');
  let rawObj = {{}};
  try {{ rawObj = JSON.parse(btn.getAttribute('data-copy') || '{{}}'); }} catch (e) {{}}
  const md = buildFindingIssueMarkdown(card, rawObj, btn.getAttribute('data-title') || 'Finding');
  if (navigator.clipboard && navigator.clipboard.writeText) {{
    navigator.clipboard.writeText(md).then(() => showToast('Issue Markdown copied')).catch(() => showToast('Copy unavailable'));
  }} else {{
    showToast('Clipboard unavailable in this browser');
  }}
  return md;
}}
function buildCombinedTests() {{
  const rep = JSON.parse(document.getElementById('audit-json').textContent || '{{}}');
  const exported = rep.exported_tests || {{}};
  const paths = Object.keys(exported).sort();
  if (!paths.length) return '';
  const parts = ['# Forkpoint Exported Regression Test Suite (' + (rep.repo || 'repo') + ' @ ' + String(rep.revision || '').slice(0, 12) + ')\\n'];
  for (const p of paths) {{
    parts.push('# === ' + p + ' ===\\n' + String(exported[p] || '').trim() + '\\n');
  }}
  return parts.join('\\n');
}}
function downloadAllTests() {{
  const bundle = buildCombinedTests();
  if (!bundle) {{ showToast('No exported regression tests available'); return ''; }}
  const filename = '{safe_file_prefix}-forkpoint-tests.py';
  const blob = new Blob([bundle], {{ type: 'text/x-python' }});
  const url = URL.createObjectURL(blob);
  const a = document.createElement('a');
  a.href = url; a.download = filename; a.click();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
  showToast('Downloaded ' + filename);
  return bundle;
}}

function openPolicyModal() {{
  evaluatePolicySim();
  openModalById('policy-modal');
}}
function closePolicyModal() {{ closeModalById('policy-modal'); }}
function evaluatePolicySim() {{
  const rep = JSON.parse(document.getElementById('audit-json').textContent || '{{}}');
  const summary = rep.summary || {{}};
  const rules = [
    ['regressions', 'historical_regressions', 'regression'],
    ['contracts', 'contract_violations', 'contract'],
    ['trojan_source', 'trojan_source_findings', 'contract'],
    ['redos', 'redos_findings', 'contract'],
    ['dead_states', 'dead_state_functions', 'dead_state'],
    ['idempotence', 'idempotence_counterexamples', 'idempotence'],
    ['commutativity', 'commutativity_counterexamples', 'commutativity']
  ];
  const useReadiness = Boolean(document.getElementById('pol-use-readiness') && document.getElementById('pol-use-readiness').checked);
  const activeCounts = {{ regression: 0, contract: 0, dead_state: 0, idempotence: 0, commutativity: 0 }};
  for (const card of document.querySelectorAll('#cards .card[data-id]')) {{
    if (useReadiness && (card.dataset.triage || 'open') === 'muted') continue;
    const sc = card.dataset.scoreCat || 'witness';
    if (sc in activeCounts) activeCounts[sc] += 1;
  }}
  const selectedRules = [];
  const triggered = [];
  for (const [rKey, sumKey, catKey] of rules) {{
    const el = document.getElementById('pol-' + rKey);
    if (el && el.checked) {{
      selectedRules.push(rKey);
      const cnt = useReadiness ? activeCounts[catKey] : Number(summary[sumKey] || 0);
      if (cnt > 0) triggered.push(rKey + '=' + cnt);
    }}
  }}
  const minHealthEl = document.getElementById('pol-min-health');
  const minHealth = minHealthEl ? Number(minHealthEl.value) : 75;
  const minHealthLbl = document.getElementById('pol-min-health-val');
  if (minHealthLbl) minHealthLbl.textContent = String(minHealth);
  const deduct = Math.min(60, activeCounts.contract * 20) + Math.min(45, activeCounts.regression * 15)
    + Math.min(30, activeCounts.dead_state * 10) + Math.min(24, activeCounts.commutativity * 8)
    + Math.min(24, activeCounts.idempotence * 8);
  const score = useReadiness ? Math.max(0, Math.min(100, 100 - deduct)) : Number((rep.scorecard && rep.scorecard.health_score) ?? (100 - deduct));
  if (score < minHealth) triggered.push('health=' + score + '<' + minHealth);
  const passed = triggered.length === 0;
  const vd = document.getElementById('policy-verdict');
  if (vd) {{
    vd.className = 'sim-verdict ' + (passed ? 'agree' : 'diverge');
    vd.textContent = passed
      ? 'CI GATE PASS (exit 0) — Score ' + score + '/100 meets threshold ' + minHealth + ' with 0 triggered rules.'
      : 'CI GATE FAIL (exit 2) — Triggered: ' + triggered.join(', ');
  }}
  const failArg = selectedRules.length ? ' --fail-on ' + selectedRules.join(',') : '';
  const cli = 'python3.11 -m forkpoint.audit . --authorized-root . --format html --out audit.html' + failArg;
  const cliEl = document.getElementById('policy-cli');
  if (cliEl) cliEl.textContent = cli;
  return {{ passed, score, minHealth, triggered, cli }};
}}
function copyPolicyCli() {{
  const cliEl = document.getElementById('policy-cli');
  const text = cliEl ? cliEl.textContent : '';
  if (navigator.clipboard && navigator.clipboard.writeText) {{
    navigator.clipboard.writeText(text).then(() => showToast('Policy CLI copied')).catch(() => showToast('Copy unavailable'));
  }} else {{ showToast('Clipboard unavailable in this browser'); }}
  return text;
}}

let focusedCardId = '';
function getVisibleCards() {{
  return Array.from(document.querySelectorAll('#cards .card[data-id]')).filter(c => c.style.display !== 'none');
}}
function setFocusedCard(card) {{
  for (const c of document.querySelectorAll('#cards .card[data-id]')) c.classList.remove('card-focused');
  if (!card) {{ focusedCardId = ''; return null; }}
  card.classList.add('card-focused');
  focusedCardId = card.dataset.id || '';
  if (card.scrollIntoView) card.scrollIntoView({{ block: 'nearest', behavior: 'smooth' }});
  return focusedCardId;
}}
function stepCardFocus(delta) {{
  const vis = getVisibleCards();
  if (!vis.length) return '';
  const idx = vis.findIndex(c => c.dataset.id === focusedCardId);
  let nextIdx = idx < 0 ? (delta >= 0 ? 0 : vis.length - 1) : (idx + delta + vis.length) % vis.length;
  return setFocusedCard(vis[nextIdx]);
}}
function triageFocusedCard(state) {{
  const vis = getVisibleCards();
  const card = vis.find(c => c.dataset.id === focusedCardId) || vis[0];
  if (!card) return false;
  setFocusedCard(card);
  const sel = card.querySelector('.triage-select');
  if (sel) {{ sel.value = state; setCardTriage(sel); return true; }}
  return false;
}}

function openShortcuts() {{ openModalById('shortcuts-modal'); }}
function closeShortcuts() {{ closeModalById('shortcuts-modal'); }}

document.addEventListener('keydown', (e) => {{
  const tag = (e.target && e.target.tagName || '').toLowerCase();
  const inInput = tag === 'input' || tag === 'textarea' || tag === 'select';
  if ((e.metaKey || e.ctrlKey) && e.key.toLowerCase() === 'k') {{
    e.preventDefault();
    const open = document.getElementById('cmdk').classList.contains('open');
    if (open) closeCmdk(); else openCmdk();
    return;
  }}
  if (e.key === 'Escape') {{ closeInspector(); closeCmdk(); closeDiffModal(); closeSimulator(); closePolicyModal(); closeShortcuts(); return; }}
  if (e.key === 'Tab' && _activeModalId) {{
    const modalEl = document.getElementById(_activeModalId);
    const focusables = _getModalFocusables(modalEl);
    if (focusables.length) {{
      const first = focusables[0];
      const last = focusables[focusables.length - 1];
      if (e.shiftKey && document.activeElement === first) {{ e.preventDefault(); last.focus(); }}
      else if (!e.shiftKey && document.activeElement === last) {{ e.preventDefault(); first.focus(); }}
    }}
    return;
  }}
  if (_activeModalId) return;
  if (inInput) return;
  const k = e.key.toLowerCase();
  if (e.key === '/') {{ e.preventDefault(); document.getElementById('q').focus(); }}
  if (k === 't') {{ toggleTheme(); }}
  if (k === 'b') {{ toggleSidebar(); }}
  if (k === 'd') {{ openDiffModal(); }}
  if (k === 'p') {{ openPolicyModal(); }}
  if (k === 'j') {{ e.preventDefault(); stepCardFocus(1); }}
  if (k === 'k') {{ e.preventDefault(); stepCardFocus(-1); }}
  if (k === 'r') {{ triageFocusedCard('reviewed'); }}
  if (k === 'f') {{ triageFocusedCard('flagged'); }}
  if (k === 'm') {{ triageFocusedCard('muted'); }}
  if (k === 'o') {{ triageFocusedCard('open'); }}
  if (e.key === 'Enter' && focusedCardId) {{
    const card = getVisibleCards().find(c => c.dataset.id === focusedCardId);
    const btn = card && card.querySelector('.inspect-btn');
    if (btn) {{ e.preventDefault(); openInspector(btn); }}
  }}
  if (e.key === '?') {{ e.preventDefault(); const open = document.getElementById('shortcuts-modal').classList.contains('open'); if (open) closeShortcuts(); else openShortcuts(); }}
}});

function showToast(msg) {{
  const el = document.getElementById('toast');
  el.textContent = msg;
  el.classList.add('show');
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => el.classList.remove('show'), 2200);
}}
function setKind(kind, btn) {{
  activeKind = kind;
  for (const b of document.querySelectorAll('[data-kind-btn]')) b.classList.remove('active');
  if (btn) btn.classList.add('active');
  else {{
    const target = document.querySelector('[data-kind-btn="' + kind + '"]');
    if (target) target.classList.add('active');
  }}
  filterCards();
}}
function setFile(path, btn) {{
  activeFile = path || '';
  for (const b of document.querySelectorAll('#file-tree .tree-item')) b.classList.remove('active');
  if (btn) btn.classList.add('active');
  filterCards();
}}
function setTriageFilter(state, btn) {{
  activeTriage = state || 'all';
  for (const b of document.querySelectorAll('[data-triage-btn]')) b.classList.remove('active');
  if (btn) btn.classList.add('active');
  filterCards();
}}
function applyChartFilter(el) {{
  const ft = el.dataset.filterType;
  const fv = el.dataset.filterVal || '';
  if (ft === 'lang') {{
    activeLang = activeLang === fv ? '' : fv;
    showToast(activeLang ? 'Language filter: ' + activeLang : 'Language filter cleared');
  }} else if (ft === 'kind') {{
    setKind(activeKind === fv ? 'all' : fv);
    return;
  }}
  filterCards();
}}
function applyPreset(preset, btn) {{
  activePreset = activePreset === preset ? '' : preset;
  for (const b of document.querySelectorAll('[data-preset-btn]')) b.classList.toggle('active', b.dataset.presetBtn === activePreset);
  filterCards();
  showToast(activePreset ? 'Preset: ' + activePreset.replace('_', ' ') : 'Preset cleared');
}}
function resetFilters() {{
  activeKind = 'all'; activeFile = ''; activeLang = ''; activeTriage = 'all'; activePreset = '';
  document.getElementById('q').value = '';
  for (const b of document.querySelectorAll('[data-kind-btn]')) b.classList.toggle('active', b.dataset.kindBtn === 'all');
  for (const b of document.querySelectorAll('[data-triage-btn]')) b.classList.toggle('active', b.dataset.triageBtn === 'all');
  for (const b of document.querySelectorAll('[data-preset-btn]')) b.classList.remove('active');
  for (const b of document.querySelectorAll('#file-tree .tree-item')) b.classList.toggle('active', !b.dataset.file);
  filterCards();
  showToast('Filters reset');
}}
function filterCards() {{
  const q = document.getElementById('q').value.trim().toLowerCase();
  let visible = 0;
  for (const el of document.querySelectorAll('#cards .card')) {{
    const matchKind = activeKind === 'all' || el.dataset.kind === activeKind;
    const matchFile = !activeFile || el.dataset.path === activeFile;
    const matchLang = !activeLang || el.dataset.lang === activeLang;
    const triage = el.dataset.triage || 'open';
    const matchTriage = activeTriage === 'all' || triage === activeTriage;
    const matchText = !q || (el.dataset.text || '').includes(q);
    let matchPreset = true;
    if (activePreset === 'blocking') matchPreset = el.dataset.scoreCat !== 'witness' && triage !== 'muted';
    else if (activePreset === 'needs_review') matchPreset = triage === 'open' || triage === 'flagged';
    else if (activePreset === 'with_notes') matchPreset = Boolean(String(el.dataset.note || '').trim());
    const show = matchKind && matchFile && matchLang && matchTriage && matchText && matchPreset;
    el.style.display = show ? '' : 'none';
    if (show) visible += 1;
  }}
  const vc = document.getElementById('visible-count');
  if (vc) vc.textContent = visible;
  const af = document.getElementById('active-filters');
  if (af) {{
    const parts = [];
    if (activeFile) parts.push('file: ' + escHtml(activeFile));
    if (activeLang) parts.push('lang: ' + escHtml(activeLang));
    if (activeTriage !== 'all') parts.push('triage: ' + escHtml(activeTriage));
    if (activePreset) parts.push('preset: ' + escHtml(activePreset));
    af.innerHTML = 'Showing <strong id="visible-count">' + visible + '</strong> of {total_cards}'
      + (parts.length ? ' &middot; ' + parts.join(' &middot; ') : '');
  }}
}}
function copyFromAttr(btn, label) {{
  const text = btn.getAttribute('data-copy') || '';
  if (navigator.clipboard && navigator.clipboard.writeText) {{
    navigator.clipboard.writeText(text).then(() => showToast(label)).catch(() => showToast('Copy unavailable'));
  }} else {{
    showToast('Clipboard unavailable in this browser');
  }}
}}
function downloadBlob(scriptId, filename, mime) {{
  const data = document.getElementById(scriptId).textContent;
  const blob = new Blob([data], {{ type: mime }});
  const url = URL.createObjectURL(blob);
  const a = document.createElement('a');
  a.href = url; a.download = filename; a.click();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
  showToast('Downloaded ' + filename);
}}
function toggleRgbAura() {{
  document.body.classList.toggle('rgb-aura');
  showToast(document.body.classList.contains('rgb-aura') ? 'RGB Aura enabled' : 'Classic mode');
}}
function applyHotspotCell(file, kind) {{
  activeFile = file || '';
  activeKind = kind || 'all';
  for (const b of document.querySelectorAll('[data-kind-btn]')) b.classList.toggle('active', b.dataset.kindBtn === activeKind);
  for (const b of document.querySelectorAll('#file-tree .tree-item')) b.classList.toggle('active', b.dataset.file === activeFile);
  filterCards();
  showToast('Filtered: ' + (activeFile || 'all') + ' (' + activeKind + ')');
}}
function sortCards(mode) {{
  const grid = document.getElementById('cards');
  if (!grid) return [];
  const cards = Array.from(document.querySelectorAll('#cards .card[data-id]'));
  const sevRank = {{ contract: 0, regression: 1, dead_state: 2, commutativity: 3, idempotence: 4, witness: 5 }};
  const triRank = {{ flagged: 0, open: 1, reviewed: 2, muted: 3 }};
  cards.sort((a, b) => {{
    if (mode === 'severity') {{
      const ra = sevRank[a.dataset.scoreCat] ?? 9;
      const rb = sevRank[b.dataset.scoreCat] ?? 9;
      if (ra !== rb) return ra - rb;
    }} else if (mode === 'file') {{
      return String(a.dataset.path || '').localeCompare(String(b.dataset.path || ''));
    }} else if (mode === 'lang') {{
      return String(a.dataset.lang || '').localeCompare(String(b.dataset.lang || ''));
    }} else if (mode === 'triage') {{
      const ta = triRank[a.dataset.triage || 'open'] ?? 9;
      const tb = triRank[b.dataset.triage || 'open'] ?? 9;
      if (ta !== tb) return ta - tb;
    }}
    return String(a.dataset.id || '').localeCompare(String(b.dataset.id || ''));
  }});
  if (grid.appendChild) {{ for (const c of cards) grid.appendChild(c); }}
  return cards.map(c => c.dataset.id);
}}
function toggleCompactView() {{
  const grid = document.getElementById('cards');
  if (!grid) return false;
  grid.classList.toggle('compact-view');
  const compact = grid.classList.contains('compact-view');
  const btn = document.getElementById('compact-btn');
  if (btn) btn.textContent = compact ? 'Card View' : 'Compact View';
  showToast(compact ? 'Compact view enabled' : 'Card view enabled');
  return compact;
}}
function toggleAllTests() {{
  const boxes = Array.from(document.querySelectorAll('#tests details'));
  const openAny = boxes.some(b => !b.open);
  for (const b of boxes) b.open = openAny;
}}

(function init() {{
  const savedTheme = safeGetStorage(THEME_STORAGE);
  if (savedTheme === 'dark') {{
    document.documentElement.setAttribute('data-theme', 'dark');
    const btn = document.getElementById('theme-btn');
    if (btn) btn.textContent = 'Light Mode (T)';
  }}
  applySavedTriage();
  filterCards();
}})();
</script>
</body>
</html>
"""


def main():
    from . import __version__

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--version", action="version", version=f"forkpoint {__version__}")
    parser.add_argument("repository", type=Path)
    parser.add_argument("--authorized-root", type=Path, required=True)
    parser.add_argument(
        "--format",
        choices=("json", "html", "sarif", "intoto", "markdown", "mermaid", "badge", "card", "csv", "witness-yaml"),
        default="json",
    )
    parser.add_argument("--out", type=Path, help="optional output path")
    parser.add_argument(
        "--contracts",
        type=Path,
        help="optional JSON behavioral contract file to model-check during the audit",
    )
    parser.add_argument(
        "--fail-on",
        default="",
        help="comma-separated CI policy gates that exit 2 if triggered: regressions,idempotence,commutativity,dead_states,contracts,trojan_source,redos,invariants,all",
    )
    parser.add_argument(
        "--sign-key-env",
        default="",
        help="optional env var holding HMAC-SHA256 key to wrap --format intoto in a signed DSSE envelope",
    )
    parser.add_argument(
        "--diff-base",
        default=None,
        help="optional Git revision (e.g., HEAD~1, commit SHA) to scope the audit strictly to files changed since that base",
    )
    args = parser.parse_args()
    fail_rules = [p.strip() for p in args.fail_on.split(",") if p.strip()]
    invalid_rules = [r for r in fail_rules if r.lower() not in POLICY_GATE_KEYS]
    if invalid_rules:
        valid_list = ", ".join(sorted(POLICY_GATE_KEYS))
        parser.error(f"Unsupported --fail-on policy: {', '.join(invalid_rules)}. Valid policies: {valid_list}")
    if args.diff_base is not None:
        ref_check = args.diff_base.strip()
        if not ref_check or ref_check.startswith("-") or ".." in ref_check or any(ch.isspace() for ch in ref_check):
            parser.error(f"Invalid --diff-base revision '{args.diff_base}'")
    contract_obj = None
    if args.contracts:
        try:
            contract_obj = json.loads(args.contracts.read_text(encoding="utf-8"))
        except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
            parser.error(f"Invalid --contracts file '{args.contracts}': {exc}")
        if not isinstance(contract_obj, dict):
            parser.error(f"Invalid --contracts file '{args.contracts}': top-level JSON value must be an object")
        if "rules" in contract_obj and (
            not isinstance(contract_obj["rules"], list)
            or any(not isinstance(r, dict) for r in contract_obj["rules"])
        ):
            parser.error(f"Invalid --contracts file '{args.contracts}': 'rules' must be a list of rule objects")
    sign_key = b""
    if args.format == "intoto" and args.sign_key_env:
        sign_key = os.environ.get(args.sign_key_env, "").encode("utf-8")
        if not sign_key:
            parser.error(f"Environment variable '{args.sign_key_env}' for --sign-key-env is unset or empty")
    if args.out:
        if args.out.exists() and args.out.is_dir():
            parser.error(f"Invalid --out path '{args.out}': path is a directory")
        if not args.out.parent.exists():
            parser.error(f"Invalid --out path '{args.out}': parent directory '{args.out.parent}' does not exist")
    report = audit_repository(
        args.repository, authorized_root=args.authorized_root,
        contract=contract_obj, diff_base=args.diff_base,
    )
    if args.diff_base is not None and report.get("status") == "unsupported":
        parser.error(str(report.get("reason", f"Unable to resolve --diff-base '{args.diff_base}'")))
    if args.format == "html":
        output = render_audit_html(report)
    elif args.format == "sarif":
        output = json.dumps(render_audit_sarif(report), indent=2, ensure_ascii=False, allow_nan=False)
    elif args.format == "intoto":
        stmt = to_intoto_statement(report)
        if sign_key:
            stmt = sign_intoto_dsse(stmt, sign_key)
        output = json.dumps(stmt, indent=2, ensure_ascii=False, allow_nan=False)
    elif args.format == "markdown":
        output = render_pr_markdown(report)
    elif args.format == "mermaid":
        output = render_mermaid_diagrams(report)
    elif args.format == "badge":
        output = render_status_badge_svg(report)
    elif args.format == "card":
        output = render_share_card_svg(report)
    elif args.format == "csv":
        output = render_findings_csv(report)
    elif args.format == "witness-yaml":
        output = render_svcomp_witness_yaml(report)
    else:
        output = json.dumps(report, indent=2, ensure_ascii=False, allow_nan=False)
    gate = evaluate_policy_gate(report, fail_rules) if fail_rules else {"passed": True, "triggered": {}}
    if args.out:
        try:
            args.out.write_text(output, encoding="utf-8")
        except OSError as exc:
            parser.error(f"Unable to write --out file '{args.out}': {exc}")
        print(json.dumps({"status": report["status"], "out": str(args.out),
                          "audit_sha256": report.get("audit_sha256"), "summary": report.get("summary"),
                          "policy_gate": gate}))
    else:
        print(output)
    if not gate["passed"]:
        sys.exit(2)


if __name__ == "__main__":
    main()

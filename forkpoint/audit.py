"""Full-repository zero-execution behavioral audit and self-contained HTML dashboard."""

import argparse
import hashlib
import html
import json
import os
from pathlib import Path
import sys
import time

from .attestation import sign_intoto_dsse, to_intoto_statement
from .cache import cache_stats
from .chronograph import analyze_history
from .composition import composition_witnesses
from .contracts import check_contract
from .export import export_regression_tests
from .invariants import transition_commutativity, transition_idempotence, transition_reachability
from .language_semantics import language_witnesses
from .repo_intelligence import inspect_repository
from .repository import snapshot, snapshot_with_history
from .sarif import render_audit_sarif
from .stateful import stateful_witnesses
from .witness import witnesses


def _seal(payload: dict) -> str:
    canonical = json.dumps(payload, sort_keys=True, ensure_ascii=True, separators=(",", ":"), allow_nan=False)
    return hashlib.sha256(canonical.encode("ascii")).hexdigest()


def audit_repository(repo_path: str | Path, *, authorized_root: str | Path,
                     include_composition: bool = True, include_history: bool = True,
                     contract: dict | None = None) -> dict:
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
    intelligence = inspect_repository(committed)
    py_sources = tuple(src for src in committed.sources if src.path.endswith(".py"))

    boundaries = []
    stateful = []
    idempotence = []
    commutativity = []
    reachability = []
    regressions = []
    exported_tests = {}

    for src in committed.sources:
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
        c_rep = check_contract(committed.sources, revision, repo_dir.name, contract)
        contract_violations = [v for v in c_rep.verdicts if v["status"] == "violated"]

    elapsed_ms = round((time.perf_counter() - started) * 1000, 2)
    idem_violations = sum(1 for item in idempotence if item["status"] == "counterexample")
    comm_violations = sum(1 for item in commutativity if item["status"] == "counterexample")
    dead_state_fns = sum(1 for item in reachability if item["status"] == "dead_states_detected")
    languages_verified = sorted(
        {bw["language"] for bw in boundaries}
        | ({"Python"} if (stateful or composed or idempotence or commutativity or reachability) else set())
    )
    payload = {
        "status": "audited",
        "repo": repo_dir.name,
        "revision": revision,
        "languages": [sym.name for sym in intelligence.languages],
        "files_indexed": len(committed.sources),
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
            "exportable_test_files": len(exported_tests),
        },
        "scorecard": {
            "total_witnesses": len(boundaries) + len(stateful) + len(composed),
            "total_invariant_violations": idem_violations + comm_violations + dead_state_fns,
            "languages_verified": languages_verified,
            "zero_execution_guarantee": True,
        },
        "boundary_witnesses": boundaries,
        "stateful_witnesses": stateful,
        "composed_witnesses": composed,
        "idempotence_findings": idempotence,
        "commutativity_findings": commutativity,
        "reachability_findings": reachability,
        "historical_regressions": regressions,
        "contract_violations": contract_violations,
        "exported_tests": exported_tests,
    }
    payload["audit_sha256"] = _seal(payload)
    payload["telemetry"] = {"elapsed_ms": elapsed_ms, "analysis_cache": cache_stats()}
    return payload


POLICY_GATE_KEYS = {
    "regressions": ("historical_regressions",),
    "idempotence": ("idempotence_counterexamples",),
    "commutativity": ("commutativity_counterexamples",),
    "dead_states": ("dead_state_functions",),
    "contracts": ("contract_violations",),
    "invariants": ("idempotence_counterexamples", "commutativity_counterexamples", "dead_state_functions"),
    "all": ("historical_regressions", "idempotence_counterexamples", "commutativity_counterexamples", "dead_state_functions", "contract_violations"),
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
    """Render a zero-network, luxury white/gold/silver/RGB interactive HTML behavioral audit dashboard."""
    esc = html.escape
    summary = report.get("summary", {})
    invariant_total = int(report.get("scorecard", {}).get(
        "total_invariant_violations",
        summary.get("idempotence_counterexamples", 0)
        + summary.get("commutativity_counterexamples", 0)
        + summary.get("dead_state_functions", 0),
    ))
    repo = esc(str(report.get("repo", "unknown")))
    rev = esc(str(report.get("revision", ""))[:12])
    full_sha = str(report.get("audit_sha256", ""))
    sha = esc(full_sha[:16])
    langs = esc(", ".join(report.get("languages", [])) or "None")
    elapsed = esc(str(report.get("telemetry", {}).get("elapsed_ms", 0)))
    cache = report.get("telemetry", {}).get("analysis_cache", {})
    hit_rate = f"{round(float(cache.get('hit_rate', 0.0)) * 100, 1)}%"

    def _safe_json_embed(obj: dict) -> str:
        return json.dumps(obj, ensure_ascii=True, allow_nan=False).replace("</", "<\\/")

    report_json_embed = _safe_json_embed(report)
    sarif_json_embed = _safe_json_embed(render_audit_sarif(report))
    intoto_json_embed = _safe_json_embed(to_intoto_statement(report))

    def _trace_svg(initial, events, ref_trace, alt_trace=None, alt_label="Rival"):
        nodes = [(repr(initial), False, "", "")]
        for i, ev in enumerate(events):
            ref_val = ref_trace[i] if i < len(ref_trace) else "?"
            div = alt_trace is not None and i < len(alt_trace) and alt_trace[i] != ref_val
            alt_txt = f"{alt_label}: {repr(alt_trace[i])}" if div else ""
            nodes.append((repr(ref_val), div, repr(ev), alt_txt))
        widths = [max(96, min(164, len(lbl) * 8 + 26)) for lbl, _, _, _ in nodes]
        gap = 64
        xs = []
        cursor = 14
        for w_box in widths:
            xs.append(cursor)
            cursor += w_box + gap
        total_w = max(320, cursor - gap + 14)
        h = 108
        parts = [
            f'<div class="trace-wrap"><svg class="trace-svg" viewBox="0 0 {total_w} {h}" '
            f'width="{total_w}" height="{h}" preserveAspectRatio="xMinYMid meet" '
            f'role="img" aria-label="State transition diagram">',
        ]
        cy = 48
        for i, (label, div, ev, alt_txt) in enumerate(nodes):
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
                f'<g class="trace-node" data-step="{i}">'
                f'<rect class="{node_cls}" x="{x}" y="{cy - 18}" width="{w_box}" height="36" rx="10" />'
                f'<text class="node-lbl" x="{cx}" y="{cy + 4}" text-anchor="middle">{esc(label[:18])}</text>'
            )
            if alt_txt:
                parts.append(f'<text class="div-lbl" x="{cx}" y="{cy + 36}" text-anchor="middle">{esc(alt_txt[:22])}</text>')
            parts.append("</g>")
        parts.append("</svg></div>")
        return "".join(parts)

    def _trace_html(initial, events, ref_trace, alt_trace=None, alt_label="Rival"):
        return _trace_svg(initial, events, ref_trace, alt_trace, alt_label)

    cards_html = []
    idx = 0

    def _add_card(kind: str, search_text: str, tag_cls: str, tag_label: str,
                  title_html: str, body_html: str, raw_obj: dict):
        nonlocal idx
        idx += 1
        raw_attr = esc(json.dumps(raw_obj, ensure_ascii=True, allow_nan=False))
        cards_html.append(
            f'<article class="card" style="--i:{idx}" data-kind="{kind}" data-text="{esc(search_text.lower())}">'
            f'<div class="card-top">'
            f'<span class="tag {tag_cls}">{tag_label}</span>'
            f'<div class="card-actions">'
            f'<button class="mini-btn inspect-btn" type="button" data-copy="{raw_attr}" data-title="{esc(tag_label)}" onclick="openInspector(this)">Inspect</button>'
            f'<button class="mini-btn" type="button" data-copy="{raw_attr}" onclick="copyFromAttr(this, \'Witness JSON copied\')">Copy</button>'
            f'</div>'
            f'</div>'
            f'<h3>{title_html}</h3>'
            f'{body_html}'
            f'</article>'
        )

    for sw in report.get("stateful_witnesses", []):
        _add_card(
            "stateful", f"{sw['path']} {sw['function']} {sw['hypothesis']}", "stateful", "Stateful Witness",
            f'{esc(sw["function"])} <span class="muted">in {esc(sw["path"])}</span>',
            f'<p class="muted">Distinguishes <code>{esc(sw["hypothesis"])}</code></p>'
            f'{_trace_html(sw["initial"], sw["events"], sw["reference_trace"], sw["alternative_trace"])}',
            sw,
        )
    for reg in report.get("historical_regressions", []):
        _add_card(
            "regression", f"{reg['path']} {reg['function']}", "regression", "Commit Regression",
            f'{esc(reg["function"])} <span class="muted">in {esc(reg["path"])}</span>',
            f'<p class="muted">Commit diff: <code>{esc(reg["previous_revision"][:8])}</code> &rarr; <code>{esc(reg["current_revision"][:8])}</code></p>'
            f'{_trace_html(reg["initial"], reg["events"], reg["current_trace"], reg["previous_trace"], "Prev")}',
            reg,
        )
    for cw in report.get("composed_witnesses", []):
        guard = cw.get("changed_guard") or {}
        _add_card(
            "composed", f"{cw['path']} {cw['function']}", "composed", "Cross-Function Composition",
            f'{esc(cw["function"])}({esc(repr(cw["argument"]))}) <span class="muted">in {esc(cw["path"])}</span>',
            f'<p>Expected: <code>{esc(repr(cw["expected"]))}</code> &middot; Rival: <code>{esc(repr(cw["alternative"]))}</code> '
            f'via guard <code>{esc(str(guard.get("original", "")))}</code> &rarr; <code>{esc(str(guard.get("replacement", "")))}</code> '
            f'at <code>{esc(str(guard.get("path", "")))}:{esc(str(guard.get("line", "")))}</code></p>',
            cw,
        )
    for idem in report.get("idempotence_findings", []):
        if idem["status"] == "counterexample":
            _add_card(
                "invariant", f"{idem['path']} {idem['function']} idempotence", "warn", "Idempotence Counterexample",
                f'{esc(idem["function"])} <span class="muted">in {esc(idem["path"])}</span>',
                f'<p>Events: <code>{esc(repr(idem["events"]))}</code> &rarr; Trace: <code>{esc(repr(idem["trace"]))}</code></p>',
                idem,
            )
    for cf in report.get("commutativity_findings", []):
        if cf["status"] == "counterexample":
            _add_card(
                "invariant", f"{cf['path']} {cf['function']} commutativity", "warn", "Order-Dependence (Commutativity)",
                f'{esc(cf["function"])} <span class="muted">in {esc(cf["path"])}</span>',
                f'<p><code>{esc(repr(cf["order_ab"]))}</code> &rarr; <code>{esc(repr(cf["trace_ab"][-1]))}</code> '
                f'vs <code>{esc(repr(cf["order_ba"]))}</code> &rarr; <code>{esc(repr(cf["trace_ba"][-1]))}</code></p>',
                cf,
            )
    for rf in report.get("reachability_findings", []):
        if rf["status"] == "dead_states_detected":
            _add_card(
                "invariant", f"{rf['path']} {rf['function']} dead state unreachable", "regression", "Dead State Detected",
                f'{esc(rf["function"])} <span class="muted">in {esc(rf["path"])}</span>',
                f'<p>Unreachable declared states: <code>{esc(repr(rf["unreachable_declared_states"]))}</code> '
                f'(reachable: <code>{esc(repr(rf["reachable_states"]))}</code>)</p>',
                rf,
            )
    for cv in report.get("contract_violations", []):
        _add_card(
            "regression", f"{cv.get('path', '')} {cv.get('function', '')} {cv.get('rule_id', '')} contract", "regression",
            "Contract Violation",
            f'{esc(str(cv.get("rule_id", "")))} <span class="muted">in {esc(str(cv.get("path", "")))}</span>',
            f'<p>{esc(str(cv.get("reason", "")))}</p>',
            cv,
        )
    for bw in report.get("boundary_witnesses", []):
        _add_card(
            "boundary", f"{bw['path']} {bw['function']} {bw['language']}", "boundary",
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

    total_cards = len(cards_html)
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
* {{ box-sizing: border-box; }}
@keyframes rgbFlow {{ 0% {{ background-position: 0% 50%; }} 100% {{ background-position: 200% 50%; }} }}
@keyframes goldShimmer {{ 0% {{ background-position: -200% 0; }} 100% {{ background-position: 200% 0; }} }}
@keyframes fadeSlideUp {{ from {{ opacity: 0; transform: translateY(14px); }} to {{ opacity: 1; transform: translateY(0); }} }}
@keyframes pulseArrow {{ 0%, 100% {{ opacity: .55; transform: translateX(0); }} 50% {{ opacity: 1; transform: translateX(2px); }} }}
@keyframes toastIn {{ from {{ opacity: 0; transform: translate(-50%, 14px); }} to {{ opacity: 1; transform: translate(-50%, 0); }} }}

body {{
  margin: 0;
  font-family: "SF Pro Text", -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, "Helvetica Neue", sans-serif;
  -webkit-font-smoothing: antialiased;
  -moz-osx-font-smoothing: grayscale;
  text-rendering: optimizeLegibility;
  font-feature-settings: "cv02", "cv03", "cv04", "cv11";
  background:
    radial-gradient(900px 420px at 8% -4%, rgba(212, 175, 55, 0.14), transparent 60%),
    radial-gradient(800px 420px at 92% 0%, rgba(192, 199, 212, 0.28), transparent 60%),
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
.wrap {{ max-width: 1140px; margin: 0 auto; padding: 30px 22px 72px; }}

.hero {{
  position: relative;
  background: linear-gradient(135deg, #ffffff 0%, #f9fafd 55%, #f1f4fa 100%);
  border: 1px solid var(--silver-200);
  border-radius: 20px;
  padding: 26px 28px;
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
  background: linear-gradient(90deg, #fff9e6, #f4f6fb, #fff9e6);
  background-size: 200% 100%;
  animation: goldShimmer 4s linear infinite;
  border: 1px solid rgba(212, 175, 55, 0.45);
  padding: 4px 12px; border-radius: 999px; margin-bottom: 10px;
}}
h1, h2, h3 {{
  font-family: "SF Pro Display", "Avenir Next", -apple-system, BlinkMacSystemFont, "Segoe UI", sans-serif;
  letter-spacing: -0.022em;
}}
h1 {{
  margin: 0 0 8px;
  font-size: clamp(1.55rem, 2.8vw, 2.1rem);
  font-weight: 800;
  color: #0f172a;
}}
.repo-accent {{ color: var(--gold-deep); }}
.meta {{ color: var(--silver-600); font-size: 0.88rem; display: flex; flex-wrap: wrap; gap: 10px 16px; }}
.meta span {{ display: inline-flex; align-items: center; gap: 5px; }}
.seal {{
  background: linear-gradient(135deg, #fffdf5, #f5f7fc);
  border: 1px solid rgba(212, 175, 55, 0.55);
  border-radius: 14px;
  padding: 10px 14px;
  text-align: right;
  box-shadow: 0 4px 14px rgba(212, 175, 55, 0.12);
}}
.seal .seal-title {{ font-size: 0.72rem; font-weight: 700; text-transform: uppercase; letter-spacing: 0.08em; color: var(--gold-deep); }}
.seal code {{ font-size: 0.85rem; background: transparent; color: var(--ink); font-weight: 700; }}

.toolbar {{
  display: flex; flex-wrap: wrap; gap: 10px; margin-top: 18px; padding-top: 16px;
  border-top: 1px solid var(--silver-200);
}}
.btn {{
  appearance: none;
  border: 1px solid var(--silver-200);
  background: linear-gradient(180deg, #ffffff 0%, #f2f5fa 100%);
  color: var(--ink);
  font-size: 0.85rem; font-weight: 650;
  padding: 9px 15px; border-radius: 11px;
  cursor: pointer;
  display: inline-flex; align-items: center; gap: 7px;
  transition: transform 0.18s ease, box-shadow 0.18s ease, border-color 0.18s ease;
  box-shadow: 0 2px 6px rgba(17, 24, 39, 0.05);
}}
.btn:hover {{
  transform: translateY(-2px);
  border-color: var(--gold);
  box-shadow: 0 8px 20px rgba(212, 175, 55, 0.22);
}}
.btn:active {{ transform: translateY(0); }}
.btn.gold {{
  background: linear-gradient(135deg, #f3d778 0%, #d4af37 55%, #b88908 100%);
  color: #1c1502; border-color: #b88908;
}}
.btn.rgb {{
  position: relative;
  background: #ffffff;
  border: 1.5px solid transparent;
  background-image: linear-gradient(#ffffff, #ffffff), var(--rgb);
  background-origin: border-box;
  background-clip: padding-box, border-box;
  background-size: 100% 100%, 200% 100%;
  animation: rgbFlow 4s linear infinite;
}}

.kpis {{
  display: grid; grid-template-columns: repeat(auto-fit, minmax(175px, 1fr));
  gap: 14px; margin: 22px 0 24px;
}}
.kpi {{
  position: relative;
  background: linear-gradient(145deg, #ffffff 0%, #f4f6fb 100%);
  border: 1px solid var(--silver-200);
  border-radius: 16px;
  padding: 16px 18px;
  box-shadow: var(--shadow);
  transition: transform 0.22s ease, box-shadow 0.22s ease, border-color 0.22s ease;
  animation: fadeSlideUp 0.5s ease both;
}}
.kpi:hover {{ transform: translateY(-4px); border-color: var(--gold); box-shadow: var(--shadow-hover); }}
.kpi .num {{
  font-size: 1.9rem; font-weight: 800; letter-spacing: -0.03em;
  background: linear-gradient(135deg, #111827 0%, #a67c00 100%);
  -webkit-background-clip: text; background-clip: text; color: transparent;
}}
.kpi .lbl {{ font-size: 0.82rem; font-weight: 600; color: var(--silver-600); margin-top: 2px; }}

.filter-bar {{
  display: flex; flex-wrap: wrap; gap: 10px; align-items: center; justify-content: space-between;
  margin-bottom: 18px;
}}
.pill-tabs {{ display: flex; flex-wrap: wrap; gap: 8px; }}
.pill-tab {{
  appearance: none;
  border: 1px solid var(--silver-200);
  background: #ffffff;
  color: var(--silver-600);
  font-size: 0.82rem; font-weight: 650;
  padding: 7px 13px; border-radius: 999px;
  cursor: pointer;
  transition: all 0.18s ease;
}}
.pill-tab:hover {{ border-color: var(--gold); color: var(--ink); }}
.pill-tab.active {{
  background: linear-gradient(135deg, #111827 0%, #2a3347 100%);
  color: #f8e396;
  border-color: var(--gold);
  box-shadow: 0 6px 16px rgba(17, 24, 39, 0.16);
}}
.search {{
  flex: 1 1 240px; max-width: 340px;
  background: #ffffff; color: var(--ink);
  border: 1px solid var(--silver-200);
  border-radius: 999px; padding: 8px 15px; font-size: 0.88rem;
  outline: none; transition: border-color 0.2s, box-shadow 0.2s;
}}
.search:focus {{ border-color: var(--gold); box-shadow: 0 0 0 3px rgba(212, 175, 55, 0.22); }}

.grid {{ display: grid; grid-template-columns: repeat(auto-fill, minmax(330px, 1fr)); gap: 16px; }}
.card {{
  background: linear-gradient(160deg, #ffffff 0%, #f8f9fd 100%);
  border: 1px solid var(--silver-200);
  border-radius: 16px;
  padding: 18px;
  box-shadow: var(--shadow);
  transition: transform 0.22s ease, box-shadow 0.22s ease, border-color 0.22s ease;
  animation: fadeSlideUp 0.45s ease both;
  animation-delay: calc(min(var(--i, 1), 12) * 45ms);
}}
.card:hover {{ transform: translateY(-4px); border-color: var(--gold); box-shadow: var(--shadow-hover); }}
.card-top {{ display: flex; justify-content: space-between; align-items: center; gap: 8px; margin-bottom: 8px; }}
.card h3 {{ margin: 4px 0 8px; font-size: 1.04rem; color: var(--ink); }}
.card p {{ margin: 6px 0; font-size: 0.9rem; }}
.muted {{ color: var(--silver-600); font-weight: 450; font-size: 0.86rem; }}

.mini-btn {{
  appearance: none;
  border: 1px solid var(--silver-200);
  background: linear-gradient(180deg, #ffffff, #eef1f7);
  color: var(--silver-600);
  font-size: 0.74rem; font-weight: 650;
  padding: 4px 10px; border-radius: 8px;
  cursor: pointer; transition: all 0.15s ease;
}}
.mini-btn:hover {{ border-color: var(--gold); color: var(--ink); background: var(--gold-soft); }}

.tag {{
  display: inline-block; font-size: 0.72rem; font-weight: 750;
  padding: 3px 10px; border-radius: 999px;
  text-transform: uppercase; letter-spacing: 0.05em;
  border: 1px solid transparent;
}}
.tag.stateful {{ background: #edf5ff; color: #0066cc; border-color: #b8d8ff; }}
.tag.boundary {{ background: #ecfdf5; color: #047857; border-color: #a7f3d0; }}
.tag.composed {{ background: #f5f0ff; color: #6d28d9; border-color: #ddd6fe; }}
.tag.regression {{ background: #fff1f4; color: #be123c; border-color: #fecdd3; }}
.tag.warn {{ background: #fffbeb; color: #b45309; border-color: #fde68a; }}

.trace {{ display: flex; flex-wrap: wrap; align-items: center; gap: 6px; margin-top: 10px; }}
.pill {{
  background: var(--silver-100); border: 1px solid var(--silver-200);
  color: var(--ink); padding: 4px 10px; border-radius: 8px;
  font-family: ui-monospace, SFMono-Regular, Menlo, monospace; font-size: 0.82rem;
}}
.pill.init {{ border-color: var(--gold); background: var(--gold-soft); }}
.pill.diverge {{ border-color: #f43f5e; background: #fff1f4; color: #9f1239; font-weight: 650; }}
.arrow {{
  color: var(--gold-deep); font-size: 0.8rem; font-weight: 700;
  font-family: ui-monospace, monospace;
  animation: pulseArrow 2.2s ease-in-out infinite;
}}
code {{
  font-family: ui-monospace, SFMono-Regular, Menlo, monospace;
  font-size: 0.86em; background: var(--silver-100); color: #1e293b;
  padding: 2px 6px; border-radius: 6px; border: 1px solid var(--silver-200);
}}

.section-head {{
  display: flex; justify-content: space-between; align-items: center; flex-wrap: wrap; gap: 10px;
  margin: 32px 0 12px;
}}
.section-head h2 {{ margin: 0; font-size: 1.2rem; }}
.test-box {{
  background: #ffffff; border: 1px solid var(--silver-200);
  border-radius: 14px; padding: 12px 16px; margin-top: 10px;
  box-shadow: var(--shadow);
}}
.test-box summary {{
  display: flex; justify-content: space-between; align-items: center; gap: 10px;
  cursor: pointer; font-weight: 650; list-style: none;
}}
pre {{
  overflow: auto; background: #f8fafc; color: #0f172a;
  border: 1px solid var(--silver-200); padding: 14px; border-radius: 10px;
  font-size: 0.82rem; margin: 12px 0 2px;
}}
pre code {{ background: transparent; border: 0; padding: 0; }}
.toast {{
  position: fixed; left: 50%; bottom: 24px; transform: translateX(-50%);
  background: linear-gradient(135deg, #111827, #273248);
  color: #f8e396; border: 1px solid var(--gold);
  padding: 10px 18px; border-radius: 999px; font-size: 0.86rem; font-weight: 650;
  box-shadow: 0 12px 30px rgba(17, 24, 39, 0.25);
  display: none; z-index: 99;
}}
.toast.show {{ display: block; animation: toastIn 0.22s ease both; }}
@keyframes dashFlow {{ to {{ stroke-dashoffset: -24; }} }}
@keyframes floatOrb {{ 0%, 100% {{ transform: translate3d(0,0,0) scale(1); }} 50% {{ transform: translate3d(18px,-16px,0) scale(1.06); }} }}
@keyframes pulseRing {{ 0%, 100% {{ stroke-opacity: 1; }} 50% {{ stroke-opacity: 0.45; }} }}
.orb {{ position: fixed; border-radius: 50%; filter: blur(60px); pointer-events: none; z-index: -1; opacity: 0.45; animation: floatOrb 11s ease-in-out infinite; }}
.orb.gold {{ width: 320px; height: 320px; top: -80px; left: -60px; background: radial-gradient(circle, rgba(212,175,55,0.45), transparent 70%); }}
.orb.silver {{ width: 340px; height: 340px; bottom: -90px; right: -70px; background: radial-gradient(circle, rgba(160,174,198,0.45), transparent 70%); animation-delay: -4s; }}
.orb.rgb {{ width: 260px; height: 260px; top: 38%; right: 6%; background: radial-gradient(circle, rgba(0,180,255,0.22), rgba(255,59,130,0.16), transparent 72%); animation-delay: -7s; }}
.card-actions {{ display: inline-flex; gap: 6px; }}
.card h3, .card p {{ overflow-wrap: anywhere; }}
.inspect-btn {{ border-color: rgba(212,175,55,0.6); color: var(--gold-deep); }}
.btn:focus-visible, .pill-tab:focus-visible, .mini-btn:focus-visible {{ outline: 2.5px solid var(--gold); outline-offset: 2px; }}
.kpi .num, code, pre {{ font-variant-numeric: tabular-nums; }}
code, pre, .edge-lbl, .node-lbl, .div-lbl {{ font-family: "SF Mono", ui-monospace, "JetBrains Mono", Menlo, Monaco, Consolas, monospace; }}
.trace-wrap {{ overflow-x: auto; padding-bottom: 4px; margin-top: 8px; }}
.trace-svg {{ display: block; overflow: visible; }}
.flow-line {{ stroke: var(--gold); stroke-width: 2.2; stroke-dasharray: 6 6; animation: dashFlow 1.2s linear infinite; }}
.edge-lbl {{ fill: var(--gold-deep); font-size: 11px; font-weight: 700; }}
.node-box {{ fill: #f4f6fb; stroke: #c5cedf; stroke-width: 1.5; transition: transform 0.2s ease, stroke 0.2s ease; }}
.node-box.init {{ fill: #fff9e6; stroke: var(--gold); stroke-width: 2; }}
.node-box.diverge {{ fill: #fff1f4; stroke: #f43f5e; stroke-width: 2.2; animation: pulseRing 1.8s ease-in-out infinite; }}
.node-lbl {{ fill: #111827; font-size: 12px; font-weight: 700; }}
.div-lbl {{ fill: #be123c; font-size: 10.5px; font-weight: 700; }}
.modal-backdrop {{ position: fixed; inset: 0; background: rgba(17,24,39,0.45); backdrop-filter: blur(6px); display: none; align-items: center; justify-content: center; padding: 20px; z-index: 120; }}
.modal-backdrop.open {{ display: flex; animation: fadeSlideUp 0.2s ease both; }}
.modal {{ width: 100%; max-width: 720px; max-height: 82vh; overflow: auto; background: linear-gradient(155deg, #ffffff 0%, #f5f7fc 100%); border: 1.5px solid var(--gold); border-radius: 18px; padding: 22px; box-shadow: 0 24px 60px rgba(17,24,39,0.25); }}
.modal-head {{ display: flex; justify-content: space-between; align-items: center; gap: 12px; border-bottom: 1px solid var(--silver-200); padding-bottom: 12px; margin-bottom: 12px; }}
.modal-head h3 {{ margin: 0; font-size: 1.12rem; }}
@media print {{
  .orb, .toolbar, .filter-bar, .card-actions, .toast, .modal-backdrop {{ display: none !important; }}
  body {{ background: #ffffff !important; }}
  .hero, .kpi, .card, .test-box {{ box-shadow: none !important; break-inside: avoid; }}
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
        </div>
      </div>
      <div class="seal">
        <div class="seal-title">Verified Audit SHA-256</div>
        <code>{sha}&hellip;</code>
      </div>
    </div>
    <div class="toolbar">
      <button class="btn gold" type="button" onclick="downloadBlob('audit-json', '{repo}-forkpoint-audit.json', 'application/json')">Download JSON Report</button>
      <button class="btn rgb" type="button" onclick="downloadBlob('audit-sarif', '{repo}-forkpoint.sarif', 'application/sarif+json')">Download SARIF 2.1.0</button>
      <button class="btn" type="button" onclick="downloadBlob('audit-intoto', '{repo}-forkpoint.intoto.json', 'application/json')">Download in-toto v1</button>
      <button class="btn" type="button" data-copy="{esc(full_sha)}" onclick="copyFromAttr(this, 'Audit SHA-256 copied')">Copy Full SHA-256</button>
      <button class="btn" type="button" onclick="toggleRgbAura()">Toggle RGB Aura</button>
      <button class="btn" type="button" onclick="toggleAllTests()">Expand / Collapse Tests</button>
      <button class="btn" type="button" onclick="window.print()">Print / Save PDF</button>
    </div>
  </header>

  <section class="kpis">
    <div class="kpi"><div class="num" data-target="{summary.get("boundary_witnesses", 0)}">{summary.get("boundary_witnesses", 0)}</div><div class="lbl">Boundary Witnesses</div></div>
    <div class="kpi"><div class="num" data-target="{summary.get("stateful_witnesses", 0)}">{summary.get("stateful_witnesses", 0)}</div><div class="lbl">Stateful Witnesses</div></div>
    <div class="kpi"><div class="num" data-target="{summary.get("composed_witnesses", 0)}">{summary.get("composed_witnesses", 0)}</div><div class="lbl">Composed Witnesses</div></div>
    <div class="kpi"><div class="num" data-target="{invariant_total}">{invariant_total}</div><div class="lbl">Invariant Violations</div></div>
    <div class="kpi"><div class="num" data-target="{summary.get("historical_regressions", 0)}">{summary.get("historical_regressions", 0)}</div><div class="lbl">Commit Regressions</div></div>
  </section>

  <section class="filter-bar">
    <div class="pill-tabs" role="tablist">
      <button class="pill-tab active" type="button" onclick="setKind('all', this)">All ({total_cards})</button>
      <button class="pill-tab" type="button" onclick="setKind('stateful', this)">Stateful ({summary.get("stateful_witnesses", 0)})</button>
      <button class="pill-tab" type="button" onclick="setKind('boundary', this)">Boundary ({summary.get("boundary_witnesses", 0)})</button>
      <button class="pill-tab" type="button" onclick="setKind('composed', this)">Composed ({summary.get("composed_witnesses", 0)})</button>
      <button class="pill-tab" type="button" onclick="setKind('invariant', this)">Invariants ({invariant_total})</button>
      <button class="pill-tab" type="button" onclick="setKind('regression', this)">Regressions ({summary.get("historical_regressions", 0)})</button>
    </div>
    <input id="q" class="search" type="search" placeholder="Search file, function, or language..." oninput="filterCards()">
  </section>

  <section class="grid" id="cards">{"".join(cards_html) or '<div class="card">No supported witnesses found in committed sources.</div>'}</section>

  <div class="section-head">
    <h2>Exported Regression Tests</h2>
    <span class="muted">{len(tests_html)} test file(s) ready for review</span>
  </div>
  <section id="tests">{"".join(tests_html) or '<p class="muted">No exportable Python witnesses found.</p>'}</section>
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
<script type="application/json" id="audit-json">{report_json_embed}</script>
<script type="application/json" id="audit-sarif">{sarif_json_embed}</script>
<script type="application/json" id="audit-intoto">{intoto_json_embed}</script>
<script>
let activeKind = 'all';
let toastTimer = null;
function openInspector(btn) {{
  const raw = btn.getAttribute('data-copy') || '{{}}';
  const title = btn.getAttribute('data-title') || 'Witness Inspector';
  document.getElementById('inspector-title').textContent = title + ' — Evidence & Payload';
  try {{
    document.getElementById('inspector-body').textContent = JSON.stringify(JSON.parse(raw), null, 2);
  }} catch (e) {{
    document.getElementById('inspector-body').textContent = raw;
  }}
  document.getElementById('inspector').classList.add('open');
}}
function closeInspector() {{
  document.getElementById('inspector').classList.remove('open');
}}
document.addEventListener('keydown', (e) => {{ if (e.key === 'Escape') closeInspector(); }});
function showToast(msg) {{
  const el = document.getElementById('toast');
  el.textContent = msg;
  el.classList.add('show');
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => el.classList.remove('show'), 2200);
}}
function setKind(kind, btn) {{
  activeKind = kind;
  for (const b of document.querySelectorAll('.pill-tab')) b.classList.remove('active');
  if (btn) btn.classList.add('active');
  filterCards();
}}
function filterCards() {{
  const q = document.getElementById('q').value.trim().toLowerCase();
  for (const el of document.querySelectorAll('#cards .card')) {{
    const matchKind = activeKind === 'all' || el.dataset.kind === activeKind;
    const matchText = !q || (el.dataset.text || '').includes(q);
    el.style.display = (matchKind && matchText) ? '' : 'none';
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
  showToast(document.body.classList.contains('rgb-aura') ? 'RGB Aura enabled' : 'Classic White/Gold/Silver mode');
}}
function toggleAllTests() {{
  const boxes = Array.from(document.querySelectorAll('#tests details'));
  const openAny = boxes.some(b => !b.open);
  for (const b of boxes) b.open = openAny;
}}
for (const num of document.querySelectorAll('.kpi .num')) {{
  const target = parseInt(num.dataset.target || '0', 10);
  if (target > 0) {{
    let cur = 0;
    const step = Math.max(1, Math.ceil(target / 18));
    const timer = setInterval(() => {{
      cur = Math.min(target, cur + step);
      num.textContent = cur;
      if (cur >= target) clearInterval(timer);
    }}, 24);
  }}
}}
</script>
</body>
</html>
"""


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("repository", type=Path)
    parser.add_argument("--authorized-root", type=Path, required=True)
    parser.add_argument("--format", choices=("json", "html", "sarif", "intoto"), default="json")
    parser.add_argument("--out", type=Path, help="optional output path")
    parser.add_argument(
        "--contracts",
        type=Path,
        help="optional JSON behavioral contract file to model-check during the audit",
    )
    parser.add_argument(
        "--fail-on",
        default="",
        help="comma-separated CI policy gates that exit 2 if triggered: regressions,idempotence,commutativity,dead_states,contracts,invariants,all",
    )
    parser.add_argument(
        "--sign-key-env",
        default="",
        help="optional env var holding HMAC-SHA256 key to wrap --format intoto in a signed DSSE envelope",
    )
    args = parser.parse_args()
    contract_obj = json.loads(args.contracts.read_text(encoding="utf-8")) if args.contracts else None
    report = audit_repository(args.repository, authorized_root=args.authorized_root, contract=contract_obj)
    if args.format == "html":
        output = render_audit_html(report)
    elif args.format == "sarif":
        output = json.dumps(render_audit_sarif(report), indent=2, ensure_ascii=False, allow_nan=False)
    elif args.format == "intoto":
        stmt = to_intoto_statement(report)
        if args.sign_key_env:
            key = os.environ.get(args.sign_key_env, "").encode("utf-8")
            stmt = sign_intoto_dsse(stmt, key)
        output = json.dumps(stmt, indent=2, ensure_ascii=False, allow_nan=False)
    else:
        output = json.dumps(report, indent=2, ensure_ascii=False, allow_nan=False)
    gate = evaluate_policy_gate(report, [p for p in args.fail_on.split(",") if p.strip()]) if args.fail_on else {"passed": True, "triggered": {}}
    if args.out:
        args.out.write_text(output, encoding="utf-8")
        print(json.dumps({"status": report["status"], "out": str(args.out),
                          "audit_sha256": report.get("audit_sha256"), "summary": report.get("summary"),
                          "policy_gate": gate}))
    else:
        print(output)
    if not gate["passed"]:
        sys.exit(2)


if __name__ == "__main__":
    main()

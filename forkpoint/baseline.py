"""Deterministic health scoring, baseline audit diffing, and CI workflow generation."""

import argparse
import hashlib
import json
from pathlib import Path
import sys


def compute_health_score(report: dict) -> dict:
    """Compute a transparent, deterministic 0-100 behavioral health score and A-F grade."""
    summary = report.get("summary", {})
    deductions = {
        "contract_violations": min(60, int(summary.get("contract_violations", 0)) * 20),
        "trojan_source_findings": min(60, int(summary.get("trojan_source_findings", 0)) * 25),
        "redos_findings": min(45, int(summary.get("redos_findings", 0)) * 15),
        "historical_regressions": min(45, int(summary.get("historical_regressions", 0)) * 15),
        "dead_state_functions": min(30, int(summary.get("dead_state_functions", 0)) * 10),
        "commutativity_counterexamples": min(24, int(summary.get("commutativity_counterexamples", 0)) * 8),
        "idempotence_counterexamples": min(24, int(summary.get("idempotence_counterexamples", 0)) * 8),
    }
    raw_score = 100 - sum(deductions.values())
    score = max(0, min(100, raw_score))
    if score >= 90:
        grade = "A"
    elif score >= 75:
        grade = "B"
    elif score >= 55:
        grade = "C"
    elif score >= 35:
        grade = "D"
    else:
        grade = "F"
    return {
        "score": score,
        "grade": grade,
        "deductions": {k: v for k, v in deductions.items() if v > 0},
        "formula": "100 - min(60,20*contracts) - min(45,15*regressions) - min(30,10*dead_states) - min(24,8*commutativity) - min(24,8*idempotence)",
    }


def _fp(category: str, parts: list[object]) -> str:
    canonical = json.dumps([category, parts], ensure_ascii=True, separators=(",", ":"))
    return hashlib.sha256(canonical.encode("ascii")).hexdigest()[:16]


def finding_fingerprints(report: dict) -> dict[str, dict]:
    """Extract stable SHA-256 fingerprints for all actionable findings in an audit report."""
    out: dict[str, dict] = {}
    blocking_cats = {"contract", "trojan_source", "redos", "regression", "dead_state", "commutativity", "idempotence"}

    for cv in report.get("contract_violations", []):
        key = _fp("contract", [cv.get("rule_id"), cv.get("path"), cv.get("function"), cv.get("kind")])
        out[key] = {"fingerprint": key, "category": "contract", "blocking": True,
                    "path": cv.get("path", ""), "function": cv.get("function", ""),
                    "detail": f"{cv.get('rule_id', '')}: {cv.get('reason', '')}"}

    for ts in report.get("trojan_source_findings", []):
        key = _fp("trojan_source", [ts.get("path"), ts.get("line"), ts.get("kind"), ts.get("cve")])
        out[key] = {"fingerprint": key, "category": "trojan_source", "blocking": True,
                    "path": ts.get("path", ""), "function": ts.get("kind", "unicode"),
                    "detail": f"{ts.get('cve', 'Unicode')} line {ts.get('line', 0)}: {ts.get('escaped_line', '')}"}

    for rd in report.get("redos_findings", []):
        key = _fp("redos", [rd.get("path"), rd.get("line"), rd.get("kind"), rd.get("pattern")])
        out[key] = {"fingerprint": key, "category": "redos", "blocking": True,
                    "path": rd.get("path", ""), "function": rd.get("call", "regex"),
                    "detail": f"{rd.get('kind', 'regex')} `{rd.get('pattern', '')}`: {rd.get('reason', '')}"}

    for reg in report.get("historical_regressions", []):
        key = _fp("regression", [reg.get("path"), reg.get("function"), reg.get("events")])
        out[key] = {"fingerprint": key, "category": "regression", "blocking": True,
                    "path": reg.get("path", ""), "function": reg.get("function", ""),
                    "detail": f"events={reg.get('events', [])} curr={reg.get('current_trace', [])}"}

    for idem in report.get("idempotence_findings", []):
        if idem.get("status") == "counterexample":
            key = _fp("idempotence", [idem.get("path"), idem.get("function"), idem.get("events")])
            out[key] = {"fingerprint": key, "category": "idempotence", "blocking": True,
                        "path": idem.get("path", ""), "function": idem.get("function", ""),
                        "detail": f"events={idem.get('events', [])} trace={idem.get('trace', [])}"}

    for cf in report.get("commutativity_findings", []):
        if cf.get("status") == "counterexample":
            key = _fp("commutativity", [cf.get("path"), cf.get("function"), cf.get("order_ab"), cf.get("order_ba")])
            out[key] = {"fingerprint": key, "category": "commutativity", "blocking": True,
                        "path": cf.get("path", ""), "function": cf.get("function", ""),
                        "detail": f"{cf.get('order_ab')} vs {cf.get('order_ba')}"}

    for rf in report.get("reachability_findings", []):
        if rf.get("status") == "dead_states_detected":
            key = _fp("dead_state", [rf.get("path"), rf.get("function"), rf.get("unreachable_declared_states")])
            out[key] = {"fingerprint": key, "category": "dead_state", "blocking": True,
                        "path": rf.get("path", ""), "function": rf.get("function", ""),
                        "detail": f"unreachable={rf.get('unreachable_declared_states', [])}"}

    for cw in report.get("composed_witnesses", []):
        key = _fp("composed", [cw.get("path"), cw.get("function"), cw.get("argument")])
        out[key] = {"fingerprint": key, "category": "composed", "blocking": False,
                    "path": cw.get("path", ""), "function": cw.get("function", ""),
                    "detail": f"arg={cw.get('argument')} expected={cw.get('expected')} vs {cw.get('alternative')}"}

    for sw in report.get("stateful_witnesses", []):
        key = _fp("stateful", [sw.get("path"), sw.get("function"), sw.get("hypothesis")])
        out[key] = {"fingerprint": key, "category": "stateful", "blocking": False,
                    "path": sw.get("path", ""), "function": sw.get("function", ""),
                    "detail": f"{sw.get('hypothesis', '')}: {sw.get('events', [])}"}

    for bw in report.get("boundary_witnesses", []):
        key = _fp("boundary", [bw.get("path"), bw.get("function"), bw.get("parameter"), bw.get("comparison"), bw.get("argument")])
        out[key] = {"fingerprint": key, "category": "boundary", "blocking": False,
                    "path": bw.get("path", ""), "function": bw.get("function", ""),
                    "detail": f"{bw.get('parameter', '')} {bw.get('comparison', '')} {bw.get('argument', '')}"}

    for item in out.values():
        item["blocking"] = item["category"] in blocking_cats
    return out


def diff_audits(baseline: dict, current: dict) -> dict:
    """Compare two Forkpoint audit JSON reports and classify NEW / RESOLVED / PERSISTENT findings."""
    base_fps = finding_fingerprints(baseline)
    curr_fps = finding_fingerprints(current)
    base_keys = set(base_fps)
    curr_keys = set(curr_fps)

    new_items = sorted((curr_fps[k] for k in curr_keys - base_keys), key=lambda x: (not x["blocking"], x["category"], x["path"]))
    resolved_items = sorted((base_fps[k] for k in base_keys - curr_keys), key=lambda x: (not x["blocking"], x["category"], x["path"]))
    persistent_items = sorted((curr_fps[k] for k in base_keys & curr_keys), key=lambda x: (not x["blocking"], x["category"], x["path"]))

    base_health = compute_health_score(baseline)
    curr_health = compute_health_score(current)
    new_blocking = sum(1 for x in new_items if x["blocking"])

    return {
        "repo": current.get("repo", baseline.get("repo", "unknown")),
        "baseline_revision": str(baseline.get("revision", ""))[:12] or "baseline",
        "current_revision": str(current.get("revision", ""))[:12] or "current",
        "baseline_health": base_health,
        "current_health": curr_health,
        "health_delta": curr_health["score"] - base_health["score"],
        "summary": {
            "new_count": len(new_items),
            "new_blocking_count": new_blocking,
            "resolved_count": len(resolved_items),
            "persistent_count": len(persistent_items),
        },
        "new": new_items,
        "resolved": resolved_items,
        "persistent": persistent_items,
    }


def render_diff_markdown(diff: dict) -> str:
    """Render a concise GitHub PR baseline diff table."""
    bh = diff["baseline_health"]
    ch = diff["current_health"]
    delta = diff["health_delta"]
    delta_str = f"+{delta}" if delta > 0 else str(delta)
    s = diff["summary"]
    lines = [
        f"## Forkpoint Baseline Diff — `{diff['repo']}`",
        "",
        f"**Commit:** `{diff['baseline_revision']}` → `{diff['current_revision']}` · "
        f"**Health:** `{bh['score']}/100 ({bh['grade']})` → `{ch['score']}/100 ({ch['grade']})` (`{delta_str}`)",
        "",
        f"| New | New Blocking | Resolved | Persistent |",
        f"| ---: | ---: | ---: | ---: |",
        f"| {s['new_count']} | {s['new_blocking_count']} | {s['resolved_count']} | {s['persistent_count']} |",
        "",
    ]
    for label, key in (("New Findings", "new"), ("Resolved Findings", "resolved"), ("Persistent Findings", "persistent")):
        items = diff.get(key, [])
        if not items:
            continue
        lines.append(f"<details{' open' if key == 'new' else ''}><summary><strong>{label} ({len(items)})</strong></summary>\n")
        lines.append("| Category | Severity | File | Function | Detail |")
        lines.append("| :--- | :--- | :--- | :--- | :--- |")
        for it in items[:40]:
            sev = "blocking" if it["blocking"] else "witness"
            detail = str(it["detail"]).replace("|", "\\|")
            lines.append(f"| `{it['category']}` | {sev} | `{it['path']}` | `{it['function']}` | {detail} |")
        lines.append("\n</details>\n")
    return "\n".join(lines) + "\n"


def generate_github_workflow(repo_name: str = "repository") -> str:
    """Generate a zero-dependency GitHub Actions workflow YAML for Forkpoint audits."""
    return f"""name: Forkpoint Behavioral Audit ({repo_name})

on:
  pull_request:
    branches: [main]
  push:
    branches: [main]

permissions:
  contents: read
  security-events: write

jobs:
  forkpoint-audit:
    runs-on: ubuntu-latest
    steps:
      - name: Checkout full history
        uses: actions/checkout@v4
        with:
          fetch-depth: 2

      - name: Set up Python 3.11
        uses: actions/setup-python@v5
        with:
          python-version: "3.11"

      - name: Run zero-execution Forkpoint audit (HTML, SARIF, PR Markdown, Badge)
        run: |
          python3 -m forkpoint.audit . --authorized-root .. --format html --out forkpoint-audit.html
          python3 -m forkpoint.audit . --authorized-root .. --format sarif --out forkpoint.sarif
          python3 -m forkpoint.audit . --authorized-root .. --format markdown --out forkpoint-pr.md
          python3 -m forkpoint.audit . --authorized-root .. --format badge --out forkpoint-badge.svg
          cat forkpoint-pr.md >> "$GITHUB_STEP_SUMMARY"

      - name: Upload SARIF to GitHub Code Scanning
        if: always()
        uses: github/codeql-action/upload-sarif@v3
        with:
          sarif_file: forkpoint.sarif

      - name: Upload interactive HTML dashboard artifact
        if: always()
        uses: actions/upload-artifact@v4
        with:
          name: forkpoint-audit-dashboard
          path: |
            forkpoint-audit.html
            forkpoint-pr.md
            forkpoint-badge.svg
"""


def main():
    from . import __version__

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--version", action="version", version=f"forkpoint {__version__}")
    sub = parser.add_subparsers(dest="command", required=True)

    p_diff = sub.add_parser("diff", help="Diff two Forkpoint audit JSON files")
    p_diff.add_argument("baseline", type=Path)
    p_diff.add_argument("current", type=Path)
    p_diff.add_argument("--format", choices=("json", "markdown"), default="json")
    p_diff.add_argument("--out", type=Path)
    p_diff.add_argument("--fail-on-new", action="store_true", help="exit 2 if new blocking findings appear")

    p_ci = sub.add_parser("init-ci", help="Generate a GitHub Actions workflow YAML")
    p_ci.add_argument("--repo-name", default="repository")
    p_ci.add_argument("--out", type=Path)

    args = parser.parse_args()
    if args.command == "diff":
        base_obj = json.loads(args.baseline.read_text(encoding="utf-8"))
        curr_obj = json.loads(args.current.read_text(encoding="utf-8"))
        diff = diff_audits(base_obj, curr_obj)
        output = render_diff_markdown(diff) if args.format == "markdown" else json.dumps(diff, indent=2, ensure_ascii=False)
        if args.out:
            args.out.parent.mkdir(parents=True, exist_ok=True)
            args.out.write_text(output, encoding="utf-8")
            print(json.dumps({"status": "ok", "out": str(args.out), "summary": diff["summary"]}))
        else:
            print(output)
        if args.fail_on_new and diff["summary"]["new_blocking_count"] > 0:
            sys.exit(2)
    elif args.command == "init-ci":
        yaml_text = generate_github_workflow(args.repo_name)
        if args.out:
            args.out.parent.mkdir(parents=True, exist_ok=True)
            args.out.write_text(yaml_text, encoding="utf-8")
            print(json.dumps({"status": "ok", "out": str(args.out)}))
        else:
            print(yaml_text)


if __name__ == "__main__":
    main()

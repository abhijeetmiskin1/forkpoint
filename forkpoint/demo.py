"""One-command polyglot behavioral showcase generator for Forkpoint."""

import argparse
import json
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory

from .attestation import to_intoto_statement, verify_audit_integrity
from .audit import audit_repository, render_audit_html
from .present import (
    render_findings_csv,
    render_mermaid_diagrams,
    render_pr_markdown,
    render_share_card_svg,
    render_status_badge_svg,
)
from .sarif import render_audit_sarif


ROUTER_V1 = '''\
INITIAL_STATE = "open"
EVENTS = ("close", "tick")

def transition(state, event):
    if event == "close":
        return "closed"
    if event == "tick" and state == "closed":
        return "processing"
    if event == "tick" and state == "processing":
        return "closed"
    if state == "archived":
        return "deleted"
    return state
'''

ROUTER_V2 = ROUTER_V1.replace('"processing"', '"active"')

ADMIT_PY = '''\
def limit_ok(n):
    return n <= 5

def admit(n):
    return "allow" if limit_ok(n + 1) else "deny"
'''

QUOTA_TS = '''\
export function checkQuota(count: number): boolean {
    return count <= 10;
}
'''

LIMITS_GO = '''\
package limits

func Allow(count int) bool {
    return count <= 25
}
'''

TIER_RS = '''\
// Polyglot Rust tier classifier!
pub fn tier(score: i32) -> i32 {
    if score >= 90 { 2 } else { 1 }
}
'''

CLAMP_C = '''\
int is_valid(int n) {
    return n >= 0;
}
'''


def run_polyglot_demo(
    out_html: Path,
    *,
    out_sarif: Path | None = None,
    out_intoto: Path | None = None,
    out_markdown: Path | None = None,
    out_mermaid: Path | None = None,
    out_badge: Path | None = None,
    out_card: Path | None = None,
    out_csv: Path | None = None,
) -> dict:
    """Build a temporary 2-commit polyglot Git repo, audit it statically, and render the dashboard."""
    with TemporaryDirectory() as directory:
        root = Path(directory)
        repo = root / "forkpoint-polyglot-showcase"
        repo.mkdir()
        for cmd in (
            ["git", "-C", str(repo), "init", "-q", "-b", "main"],
            ["git", "-C", str(repo), "config", "user.name", "Forkpoint Demo"],
            ["git", "-C", str(repo), "config", "user.email", "demo@forkpoint.local"],
        ):
            subprocess.run(cmd, check=True)
        (repo / "router.py").write_text(ROUTER_V1, encoding="utf-8")
        (repo / "admit.py").write_text(ADMIT_PY, encoding="utf-8")
        (repo / "quota.ts").write_text(QUOTA_TS, encoding="utf-8")
        (repo / "limits.go").write_text(LIMITS_GO, encoding="utf-8")
        (repo / "tier.rs").write_text(TIER_RS, encoding="utf-8")
        (repo / "clamp.c").write_text(CLAMP_C, encoding="utf-8")
        subprocess.run(["git", "-C", str(repo), "add", "."], check=True)
        subprocess.run(["git", "-C", str(repo), "commit", "-qm", "v1 baseline"], check=True)

        (repo / "router.py").write_text(ROUTER_V2, encoding="utf-8")
        subprocess.run(["git", "-C", str(repo), "add", "router.py"], check=True)
        subprocess.run(["git", "-C", str(repo), "commit", "-qm", "v2 rename processing to active"], check=True)

        report = audit_repository(repo, authorized_root=root)
        integrity = verify_audit_integrity(report)
        out_html.parent.mkdir(parents=True, exist_ok=True)
        out_html.write_text(render_audit_html(report), encoding="utf-8")
        extras = (
            (out_sarif, lambda: json.dumps(render_audit_sarif(report), indent=2, ensure_ascii=False, allow_nan=False)),
            (out_intoto, lambda: json.dumps(to_intoto_statement(report), indent=2, ensure_ascii=False, allow_nan=False)),
            (out_markdown, lambda: render_pr_markdown(report)),
            (out_mermaid, lambda: render_mermaid_diagrams(report)),
            (out_badge, lambda: render_status_badge_svg(report)),
            (out_card, lambda: render_share_card_svg(report)),
            (out_csv, lambda: render_findings_csv(report)),
        )
        written = {}
        for dest, producer in extras:
            if dest is not None:
                dest.parent.mkdir(parents=True, exist_ok=True)
                dest.write_text(producer(), encoding="utf-8")
                written[dest.name] = str(dest)
        return {
            "status": "ok",
            "out_html": str(out_html),
            "outputs": written,
            "integrity_valid": integrity["valid"],
            "audit_sha256": report["audit_sha256"],
            "summary": report["summary"],
            "scorecard": report["scorecard"],
        }


def main():
    from . import __version__

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--version", action="version", version=f"forkpoint {__version__}")
    parser.add_argument("--out", type=Path, default=Path("/tmp/forkpoint-showcase.html"))
    parser.add_argument("--sarif", type=Path, help="optional SARIF 2.1.0 output path")
    parser.add_argument("--intoto", type=Path, help="optional in-toto v1 output path")
    parser.add_argument("--markdown", type=Path, help="optional PR Markdown summary output path")
    parser.add_argument("--mermaid", type=Path, help="optional Mermaid stateDiagram-v2 output path")
    parser.add_argument("--badge", type=Path, help="optional SVG status badge output path")
    parser.add_argument("--card", type=Path, help="optional 1200x630 SVG share card output path")
    parser.add_argument("--csv", type=Path, help="optional CSV findings output path")
    args = parser.parse_args()
    result = run_polyglot_demo(
        args.out,
        out_sarif=args.sarif,
        out_intoto=args.intoto,
        out_markdown=args.markdown,
        out_mermaid=args.mermaid,
        out_badge=args.badge,
        out_card=args.card,
        out_csv=args.csv,
    )
    print(json.dumps(result, indent=2, ensure_ascii=True, allow_nan=False))


if __name__ == "__main__":
    main()

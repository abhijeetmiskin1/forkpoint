# Forkpoint Feature Discovery Report

- **Project**: Forkpoint (`/Users/abhijeetmiskin/AppData/IICPC`)
- **Research Dates**: Cycle 1 (2026-12-30) · Cycle 2 (2026-12-30)
- **Hard Constraints**: Python 3.11 stdlib + Git only, zero external runtime dependencies, zero network calls during analysis, zero execution of candidate code, preserve all existing unit tests and Directive 06 invariants.

## 1. Project Baseline Inventory

| Capability | Status | Location | Notes |
| :--- | :--- | :--- | :--- |
| Zero-execution behavioral audit (`json`, `html`, `sarif`, `intoto`, `markdown`, `mermaid`, `badge`, `card`, `csv`) | Fully functional | `forkpoint/audit.py`, `forkpoint/present.py` | Cycle 1 added F1–F9; Cycle 2 added F10–F13 |
| Deterministic 0–100 Health Score (A–F grades) & live triage-adjusted readiness | Fully functional | `forkpoint/baseline.py`, `forkpoint/audit.py`, `forkpoint/present.py` | Cycle 2 (F10) |
| Stable SHA-256 finding fingerprints & baseline diff CLI (`--fail-on-new`) | Fully functional | `forkpoint/baseline.py` | Cycle 2 (F11) |
| Zero-dependency GitHub Actions workflow generator (`init-ci`) | Fully functional | `forkpoint/baseline.py` | Cycle 2 (F12) |
| Offline in-browser Baseline Diff modal (`FileReader`, zero network) | Fully functional | `forkpoint/audit.py` | Cycle 2 (F13) |
| 7-language boundary witnesses | Fully functional | `forkpoint/witness.py`, `language_semantics.py` | Python, JS, TS, Java, C, Go, Rust |
| Unbounded temporal contract checking (`FP008`) | Fully functional | `forkpoint/contracts.py` | Fixed-point closure proven in `512970d` |
| Multi-violation CEGIS repair | Fully functional | `forkpoint/repair.py` | Synthesizes minimal verified unified diffs |
| Pre-commit patch firewall | Fully functional | `forkpoint/patch_gate.py` | Exact boundary evaluation across unequal thresholds |
| 9-tool MCP server | Fully functional | `forkpoint/mcp_server.py` | Stdio JSON-RPC for Claude Desktop / Cursor / Windsurf |

## 2. Live Ecosystem Research (Verified Sources)

### Cycle 1 Sources
| Source / Project | URL | Verified Capability | Integration Strategy |
| :--- | :--- | :--- | :--- |
| **naveen-ithappu/sarif-explorer** | https://github.com/naveen-ithappu/sarif-explorer | Zero-dep HTML SARIF viewer with collapsible file tree, per-file violation counts, stats dashboard | Adapt file-tree & per-file density UX directly in `render_audit_html()` (F4) |
| **SiteQ8/Naqsha** | https://github.com/SiteQ8/Naqsha | Self-contained HTML SVG diagrams with click-to-focus node highlight, `/` search, `T` dark/light toggle, `Esc` clear, `prefers-reduced-motion`, clean SVG + `1200×630` share card | Adapt interactive SVG focus, keyboard shortcuts, reduced-motion, and share card SVG (F3, F6, F7, F9) |
| **noviciusss/AgentGuard** | https://github.com/noviciusss/AgentGuard | Offline AST-only analyzer with Mermaid graph visualizer for PRs/docs | Implement deterministic Mermaid `stateDiagram-v2` exporter (F2) |
| **AAH20/ast-cadence** | https://github.com/AAH20/ast-cadence | Python AST to `stateDiagram-v2` workflow visualization | Pattern confirmation for stdlib-only Mermaid export (F2) |
| **b-zurg/sarif-to-markdown** | https://github.com/marketplace/actions/sarif-markdown-report | CI-ready Markdown summary with severity tables, collapsible `<details>` blocks | Implement native `render_pr_markdown()` (F1) |
| **SafeAI Static Analysis** | https://github.com/marketplace/actions/safeai-static-analysis | `--pr-comment` reviewer-facing Markdown with explicit assurance boundary section | Include zero-execution assurance boundary in PR Markdown (F1) |
| **cmdk / Raycast pattern (Product Hunt)** | https://www.producthunt.com/products/cmdk/alternatives | Universal `⌘K` / `Ctrl+K` fuzzy command palette | Zero-dep native JS command palette in `render_audit_html()` (F6) |

### Cycle 2 Sources (Dec 2026)
| Source / Project | URL | Verified Capability | Integration Strategy |
| :--- | :--- | :--- | :--- |
| **Jeffboyz/slogscope-qnx** | https://github.com/Jeffboyz/slogscope-qnx | Deterministic 0–100 health score (A–F grades), baseline diff (`new / resolved / persistent`), `--fail-on new-errors` exit code 2 | Implemented `compute_health_score()`, `diff_audits()`, `--fail-on-new` exit code 2 (F10, F11) |
| **salekinnewaz/playwright-summary-reporter** | https://github.com/salekinnewaz/playwright-summary-reporter?ref=hackernoon.com | Single-file offline HTML triage console, History Diff (`New / Fixed / Still Failing`), live mute/unmute recalculating Readiness Score, Compare Runs modal | Implemented live triage-adjusted Readiness pill + `#diff-modal` offline `FileReader` comparator (F10, F13) |
| **koyan9/spring-correctness-linter** | https://github.com/koyan9/spring-correctness-linter | Baseline-friendly adoption so legacy repos focus only on newly introduced findings (`baseline-diff.json`, `baseline-diff.html`) | Added stable SHA-256 `finding_fingerprints()` and baseline diff Markdown/JSON output (F11) |
| **sett-and-hive/sarif-to-comment-action** | https://github.com/marketplace/actions/sarif-to-comment-action | PR comment workflow for SARIF findings | Added zero-dep GitHub Actions generator `init-ci` (F12) |
| **0github.com heatmap diff viewer** | https://news.ycombinator.com/item?id=45760321 | Attention heatmap PR review UX | Informed visual `NEW` / `RESOLVED` diff row hierarchy in `#diff-modal` (F13) |

## 3. Cycle 2 Features Implemented (`F10–F13`)

- **F10 — Deterministic 0–100 Behavioral Health Score (A–F Grades) + Live Triage-Adjusted Readiness**: Computed transparently in `forkpoint/baseline.py` (`compute_health_score`), wired into `audit_repository()` scorecard, `render_pr_markdown()`, `render_share_card_svg()`, and `render_audit_html()` hero seal badge + live readiness pill recalculated on mute/unmute while keeping the verified Health Score immutable.
- **F11 — Baseline Audit Diffing CLI (`forkpoint.baseline diff`)**: SHA-256 canonical finding fingerprints classifying `NEW`, `RESOLVED`, and `PERSISTENT` findings across any two Forkpoint JSON audits, with Markdown PR table output and `--fail-on-new` exit code `2`.
- **F12 — Zero-Dependency GitHub Actions Workflow Generator (`forkpoint.baseline init-ci`)**: Generates a ready-to-commit `.github/workflows/forkpoint-audit.yml` running HTML, SARIF, PR Markdown, and SVG badge exports with CodeQL SARIF upload and artifact retention.
- **F13 — In-Browser Offline Baseline Diff Modal (`#diff-modal`)**: Toolbar button and `⌘K` action opening a local `FileReader` comparator that classifies `NEW`, `NEW BLOCKING`, `RESOLVED`, and `PERSISTENT` findings entirely in-browser with zero network calls and full CSP `default-src 'none'` compliance.

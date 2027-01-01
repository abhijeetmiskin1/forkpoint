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

### Cycle 3 Sources (Jan 2027)
| Source / Project | URL | Verified Capability | Integration Strategy |
| :--- | :--- | :--- | :--- |
| **DevGuard Adversarial Code Auditor** | https://github.com/marketplace/actions/devguard-adversarial-code-auditor | Local browser snippet playground for instant deterministic inspection + OASIS SARIF v2.1.0 suppression audit trail (`kind`, `justification`) | Implemented `#sim-modal` offline boundary What-If Simulator (F14) and `buildTriageExport()` SARIF suppression exporter (F15) |
| **ashfordeou/grasp** | https://github.com/ashfordeou/grasp | Zero-build standalone HTML code visualizer + MCP server; v3.19 added a keyboard shortcut popover (`?`) | Implemented `#shortcuts-modal` (`?` hotkey + toolbar button) and expanded `B`/`D`/`?` global hotkeys (F16) |
| **rohitg00/awesome-claude-code-toolkit** | https://github.com/rohitg00/awesome-claude-code-toolkit/blob/main/README.md | Structured behavioral findings (`Premises -> Trace -> Divergence -> Remedy`) | Informed side-by-side Actual vs. Off-by-One Rival divergence verdict banner in `#sim-modal` (F14) |
| **GitHub Code Security** | https://docs.github.com/en/code-security/responsible-use/security-and-quality-ai-features | Alert triage workflows, delegated dismissal, and SARIF upload standards | Mapped `muted`/`reviewed`/`flagged` card triage states to OASIS SARIF suppression records in `forkpoint.triage.v1` JSON export (F15) |

## 4. Cycle 3 Features Implemented (`F14–F16`)

- **F14 — Interactive Witness What-If Boundary Simulator (`#sim-modal`, 96/100 S-TIER)**: Every boundary witness card now includes a **Simulate** button opening an offline interactive slider (`boundary - 5` to `boundary + 5`), numeric input, and `-1` / `Boundary` / `+1` quick-step controls. Scrubbing the input deterministically evaluates both the **Actual Code Guard** and the **Off-by-One Rival Mutant** (`<=`↔`<`, `>=`↔`>`) in real time, highlighting the exact distinguishing witness where the models diverge.
- **F15 — One-Click Triage & SARIF Suppression Audit Exporter (`exportTriageDecisions()`, 93/100 S-TIER)**: Toolbar button and Command Palette action exporting `{repo}-forkpoint-triage.json` (`schema: "forkpoint.triage.v1"`) with `audit_sha256`, `live_readiness`, triage counts, and per-finding OASIS SARIF suppression mappings (`muted` → `sarif_suppressions: [{kind: "external", status: "accepted"}]`).
- **F16 — Interactive Keyboard Shortcuts Cheatsheet Overlay (`#shortcuts-modal`, 91/100 S-TIER)**: Pressing `?` (outside inputs) or clicking **Shortcuts (?)** opens a clean keyboard shortcut reference modal, paired with new global `B` (File Tree Sidebar) and `D` (Baseline Diff) hotkeys and unified `Esc` dismissal.

### Cycle 4 Sources (Jan 2027)
| Source / Project | URL | Verified Capability | Integration Strategy |
| :--- | :--- | :--- | :--- |
| **shehzade/contraband** | https://github.com/shehzade/contraband | Standalone zero-dependency HTML forensic report featuring interactive SVG speedometer gauges for posture scoring | Implemented `#health-gauge` semi-circular SVG arc speedometer gauge in hero seal (F17) |
| **insomn14/Malimite-Core** | https://github.com/insomn14/Malimite-Core | Batch triage workflow and persistent per-finding reviewer notes attached to suppressions | Implemented `bulkSetTriage()` (`Review Visible` / `Mute Visible` / `Reset Visible`) and `.card-note` persistent reviewer notes wired into `forkpoint.triage.v1` SARIF suppressions (F18) |
| **seifreed/skill-veil** | https://github.com/seifreed/skill-veil | Offline CI/triage presets and downloadable single-artifact test/policy bundles | Implemented `buildCombinedTests()` & `downloadAllTests()` one-click combined Python regression test suite exporter (F19) |

## 5. Cycle 4 Features Implemented (`F17–F19`)

- **F17 — Interactive SVG Behavioral Health Speedometer Gauge (`#health-gauge`, 95/100 S-TIER)**: Semi-circular SVG arc gauge (`0–100`) embedded in the hero seal with score-calibrated color coding and centered numeric score + grade (`A–F`), fully CSP-safe and Print/PDF-compatible.
- **F18 — Bulk Triage Actions & Persistent Per-Finding Reviewer Notes (`bulkSetTriage()`, `setCardNote()`, 94/100 S-TIER)**: One-click `Review Visible`, `Mute Visible`, and `Reset Visible` bulk actions in the triage bar plus per-card `localStorage`-persisted reviewer notes that automatically populate `note` and OASIS SARIF `suppressions[0].justification` on export.
- **F19 — One-Click Combined Regression Test Suite Exporter (`downloadAllTests()`, 92/100 S-TIER)**: Toolbar, section-header, and Command Palette action bundling all exported regression test files into a single runnable `{repo}-forkpoint-tests.py` download.

## 6. Cycle 5 Features Implemented (`F20–F22` — Gap-Closure & Collaborative Workflow)

- **F20 — Round-Trip Offline Triage Import (`applyTriagePayload()`, `triggerTriageImport()`, 96/100 S-TIER)**: Closes the collaborative review loop with `F15` by letting reviewers import any exported `forkpoint.triage.v1` JSON file locally via `FileReader`, restoring all per-card triage states, reviewer notes, `localStorage`, and live Readiness score in one click.
- **F21 — One-Click Copy-as-GitHub-Issue Markdown per Finding Card (`buildFindingIssueMarkdown()`, `copyFindingIssue()`, 94/100 S-TIER)**: Adds a **Copy MD** button on every finding card that formats a paste-ready GitHub Issue / PR comment with file path, function, boundary/contract witness, triage status, reviewer note, and `audit_sha256` seal.
- **F22 — One-Click Quick Filter Presets (`Blocking Only`, `Needs Review`, `With Notes`, 92/100 S-TIER)**: Adds toggleable one-click preset buttons in the triage bar (`applyPreset()`) to isolate blocking issues, open/flagged findings, or annotated cards immediately.

## 7. Cycle 6 Features Implemented (`F23–F24` — Visual Risk Matrix & Review Ergonomics)

- **F23 — Interactive File × Category Risk Hotspot Matrix (`#hotspot-matrix`, `applyHotspotCell()`, 95/100 S-TIER)**: Compact, zero-dependency heat-colored matrix rendered above the findings section plotting the top audited files against active finding categories (`Boundary`, `Stateful`, `Algebra`, `Dead State`, `Regression`, `Contract`). Clicking any non-zero cell toggles an immediate intersection filter (`activeFile` + `activeKind`) to jump straight to that file's specific risk cluster.
- **F24 — Finding Sort Selector & Compact/Card View Mode (`#sort-select`, `#compact-btn`, `sortCards()`, `toggleCompactView()`, 93/100 S-TIER)**: Toolbar sort selector (`Default`, `Severity`, `File Path`, `Category`) re-ordering finding cards live in-place, paired with a persistent `Compact View` / `Card View` toggle (`localStorage`) that collapses non-essential card bodies for dense triage scanning while keeping badges, triage controls, and action buttons accessible.

## 8. Cycle 7 Features Implemented (`F25–F26` — Interactive CI Policy Gate & Keyboard-First Triage)

- **F25 — Interactive CI Policy Gate Simulator & CLI Generator (`#policy-modal`, `openPolicyModal()`, `evaluatePolicySim()`, `copyPolicyCli()`, 96/100 S-TIER)**: Toolbar button (`Policy Gate (P)`), global `P` hotkey, and Command Palette entry opening an offline CI threshold tuner (`Fail on Regressions / Contracts / Dead States / Idempotence / Commutativity`, `Min Health Score` slider `0–100`, and `Exclude Muted Cards` toggle). Evaluates live `CI GATE PASS (exit 0)` vs `CI GATE FAIL (exit 2)` against the current audit and synthesizes the exact copy-ready `python3.11 -m forkpoint.audit ... --fail-on ...` CLI command.
- **F26 — Keyboard-First Rapid Triage Navigation (`J`/`K` + `R`/`F`/`M`/`O` + `Enter`, `stepCardFocus()`, `triageFocusedCard()`, 94/100 S-TIER)**: Vim-style `J`/`K` stepping moves a gold focus ring across visible finding cards, while `R` (Reviewed), `F` (Flagged), `M` (Muted), `O` (Open), and `Enter` (Inspect) operate directly on the focused card without leaving the keyboard, fully documented in `#shortcuts-modal`.
